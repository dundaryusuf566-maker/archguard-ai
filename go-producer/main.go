// Scan literal SDK topics and inline Go subscribers.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/scanner"
	"go/token"
	"io/fs"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

const eventsPackage = "example.com/archguard/pilot/events"

// sdk mirrors an entry of events_config.py. Without ARCHGUARD_EVENT_SDKS only the pilot SDK is known.
type sdk struct {
	ID         string   `json:"id"`
	Module     string   `json:"module"`
	Publish    []string `json:"publish"`
	Subscribe  []string `json:"subscribe"`
	TopicArg   int      `json:"topicArg"`
	PayloadArg *int     `json:"payloadArg"`
	HandlerArg *int     `json:"handlerArg"`
}

func loadSDKs() ([]sdk, error) {
	one := 1
	defaults := []sdk{{ID: "archguard-go", Module: eventsPackage, Publish: []string{"Publish"},
		Subscribe: []string{"Subscribe"}, PayloadArg: &one, HandlerArg: &one}}
	raw := os.Getenv("ARCHGUARD_EVENT_SDKS")
	if raw == "" {
		return defaults, nil
	}
	var sdks []sdk
	if err := json.Unmarshal([]byte(raw), &sdks); err != nil {
		return nil, fmt.Errorf("ARCHGUARD_EVENT_SDKS okunamadı: %w", err)
	}
	return sdks, nil
}

func contains(names []string, name string) bool {
	for _, item := range names {
		if item == name {
			return true
		}
	}
	return false
}

type hit struct {
	Service          string `json:"service"`
	File             string `json:"file"`
	Line             int    `json:"line"`
	Topic            string `json:"topic"`
	Field            string `json:"field,omitempty"`
	SubscriptionLine int    `json:"subscriptionLine,omitempty"`
}

type report struct {
	References    []reference `json:"references"`
	Publications  []hit       `json:"publications"`
	Subscriptions []hit       `json:"subscriptions"`
	Hits          []hit       `json:"hits"`
	Unresolved    []dynamic   `json:"unresolved"`
	Unparsed      []broken    `json:"unparsed"`
}

// A source file that could not be parsed. It is skipped and reported, never ignored.
type broken struct {
	Service string `json:"service"`
	File    string `json:"file"`
	Line    int    `json:"line"`
	Reason  string `json:"reason"`
}

// An SDK call whose topic is only known at run time. Reported, never dropped.
type dynamic struct {
	Service string `json:"service"`
	File    string `json:"file"`
	Line    int    `json:"line"`
	Kind    string `json:"kind"`
	Role    string `json:"role"`
	Reason  string `json:"reason"`
}

// A string literal, or an identifier bound to a single string constant in the same file.
func constant(expr ast.Expr) string {
	if value := literal(expr); value != "" {
		return value
	}
	id, ok := ast.Unparen(expr).(*ast.Ident)
	if !ok || id.Obj == nil || id.Obj.Kind != ast.Con {
		return ""
	}
	spec, ok := id.Obj.Decl.(*ast.ValueSpec)
	if !ok || spec.Type != nil && fmt.Sprint(spec.Type) != "string" {
		return ""
	}
	for index, name := range spec.Names {
		if name.Name == id.Name && index < len(spec.Values) {
			return literal(spec.Values[index])
		}
	}
	return ""
}

type reference struct {
	Service string `json:"service"`
	File    string `json:"file"`
	Line    int    `json:"line"`
	Kind    string `json:"kind"`
	Target  string `json:"target"`
}

func literal(expr ast.Expr) string {
	arg, ok := ast.Unparen(expr).(*ast.BasicLit)
	if !ok || arg.Kind != token.STRING {
		return ""
	}
	value, _ := strconv.Unquote(arg.Value)
	return value
}

// Discard credentials, URL parameters and request paths before producing output.
func endpoint(kind, value string) string {
	u, err := url.Parse(value)
	if err != nil || u.Hostname() == "" {
		return ""
	}
	host := strings.ToLower(u.Hostname())
	if strings.Contains(host, ":") {
		host = "[" + host + "]"
	}
	port := u.Port()
	if kind == "database" {
		if (u.Scheme != "postgres" && u.Scheme != "postgresql") || len(u.Path) < 2 || strings.Contains(u.Path[1:], "/") {
			return ""
		}
		if port == "" {
			port = "5432"
		}
		return host + ":" + port + u.Path
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		return ""
	}
	if port != "" && !(u.Scheme == "https" && port == "443" || u.Scheme == "http" && port == "80") {
		host += ":" + port
	}
	return host
}

func reads(handler ast.Expr, site hit, fset *token.FileSet, result *report) {
	fn, ok := handler.(*ast.FuncLit)
	if !ok || len(fn.Type.Params.List) != 1 || len(fn.Type.Params.List[0].Names) != 1 {
		return
	}
	param := fn.Type.Params.List[0].Names[0].Obj
	if param == nil {
		return
	}
	writes := map[ast.Expr]bool{}
	inner := map[ast.Expr]bool{} // index expressions read through an outer one: payload["a"].(map[string]any)["b"]
	ast.Inspect(fn.Body, func(node ast.Node) bool {
		if assign, ok := node.(*ast.AssignStmt); ok && assign.Tok == token.ASSIGN {
			for _, lhs := range assign.Lhs {
				writes[ast.Unparen(lhs)] = true
			}
		}
		if index, ok := node.(*ast.IndexExpr); ok {
			if below, ok := unwrapRead(index.X).(*ast.IndexExpr); ok {
				inner[below] = true
			}
		}
		return true
	})
	ast.Inspect(fn.Body, func(node ast.Node) bool {
		index, ok := node.(*ast.IndexExpr)
		if !ok || writes[index] || inner[index] {
			return true
		}
		keys, first, ok := readPath(index, param)
		if !ok || len(keys) == 0 {
			return true
		}
		read := site
		read.SubscriptionLine = site.Line
		read.Line = fset.PositionFor(first.Pos(), false).Line
		read.Field = strings.Join(keys, ".")
		result.Hits = append(result.Hits, read)
		return true
	})
}

// unwrapRead drops parentheses and type assertions around a map read.
func unwrapRead(expr ast.Expr) ast.Expr {
	for {
		switch e := expr.(type) {
		case *ast.ParenExpr:
			expr = e.X
		case *ast.TypeAssertExpr:
			expr = e.X
		default:
			return expr
		}
	}
}

// readPath returns the string keys of payload["a"]["b"]... (Tur 6e: nested fields), the first key literal, and
// whether the chain starts at the handler's payload parameter. A numeric index (a list element) is skipped.
func readPath(expr ast.Expr, param *ast.Object) ([]string, *ast.BasicLit, bool) {
	switch e := unwrapRead(expr).(type) {
	case *ast.Ident:
		return nil, nil, e.Obj == param
	case *ast.IndexExpr:
		keys, first, ok := readPath(e.X, param)
		if !ok {
			return nil, nil, false
		}
		key, isLit := e.Index.(*ast.BasicLit)
		if !isLit {
			return nil, nil, false
		}
		if key.Kind == token.INT && len(keys) > 0 {
			return keys, first, true
		}
		if key.Kind != token.STRING {
			return nil, nil, false
		}
		value, err := strconv.Unquote(key.Value)
		if err != nil {
			return nil, nil, false
		}
		if first == nil {
			first = key
		}
		return append(keys, value), first, true
	}
	return nil, nil, false
}

func scan(root string) (*report, error) {
	result := &report{Publications: []hit{}, Subscriptions: []hit{}, Hits: []hit{}, References: []reference{}, Unresolved: []dynamic{}, Unparsed: []broken{}}
	sdks, err := loadSDKs()
	if err != nil {
		return nil, err
	}
	events := map[string]*sdk{}
	for index := range sdks {
		if events[sdks[index].Module] == nil {
			events[sdks[index].Module] = &sdks[index]
		}
	}
	info, err := os.Stat(root)
	if err != nil {
		return nil, err
	}
	if !info.IsDir() {
		return nil, fmt.Errorf("%s: üretici dizini bekleniyor", root)
	}
	err = filepath.WalkDir(root, func(path string, entry fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if entry.IsDir() {
			if path != root && (strings.HasPrefix(entry.Name(), ".") || entry.Name() == "vendor" || entry.Name() == "node_modules") {
				return filepath.SkipDir
			}
			return nil
		}
		if !entry.Type().IsRegular() || !strings.HasSuffix(path, ".go") || strings.HasSuffix(path, "_test.go") {
			return nil
		}
		fset := token.NewFileSet()
		relative, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		service, _, _ := strings.Cut(filepath.ToSlash(relative), "/")
		file, err := parser.ParseFile(fset, path, nil, 0)
		if err != nil {
			line := 0
			if list, ok := err.(scanner.ErrorList); ok && len(list) > 0 {
				line = list[0].Pos.Line
			}
			result.Unparsed = append(result.Unparsed, broken{service, path, line, "go-syntax"})
			return nil
		}
		record := func(pos token.Pos, kind, target string) {
			result.References = append(result.References, reference{service, path, fset.PositionFor(pos, false).Line, kind, target})
		}
		aliases := map[string]string{}
		for _, imp := range file.Imports {
			pkg := literal(imp.Path)
			record(imp.Pos(), "import", pkg)
			if events[pkg] != nil || pkg == "net/http" || pkg == "database/sql" {
				name := filepath.Base(pkg)
				if imp.Name != nil {
					name = imp.Name.Name
				}
				aliases[name] = pkg
			}
		}
		ast.Inspect(file, func(node ast.Node) bool {
			call, ok := node.(*ast.CallExpr)
			if !ok || len(call.Args) == 0 {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok {
				return true
			}
			pkg, ok := sel.X.(*ast.Ident)
			if !ok || pkg.Obj != nil {
				return true
			}
			switch aliases[pkg.Name] {
			case "net/http":
				switch sel.Sel.Name {
				case "Get", "Head", "Post", "PostForm":
					record(call.Pos(), "http", endpoint("http", literal(call.Args[0])))
				}
			case "database/sql":
				if sel.Sel.Name == "Open" && len(call.Args) == 2 {
					driver := literal(call.Args[0])
					if driver == "postgres" || driver == "pgx" {
						record(call.Pos(), "database", endpoint("database", literal(call.Args[1])))
					}
				}
			}
			sdk := events[aliases[pkg.Name]]
			if sdk == nil {
				return true
			}
			role := ""
			if contains(sdk.Publish, sel.Sel.Name) {
				role = "publish"
			} else if contains(sdk.Subscribe, sel.Sel.Name) {
				role = "subscribe"
			}
			required := sdk.PayloadArg
			if role == "subscribe" {
				required = sdk.HandlerArg
			}
			if role == "" || sdk.TopicArg >= len(call.Args) || (required != nil && *required >= len(call.Args)) {
				return true
			}
			topics := []ast.Expr{call.Args[sdk.TopicArg]}
			if list, ok := ast.Unparen(call.Args[sdk.TopicArg]).(*ast.CompositeLit); ok && len(list.Elts) > 0 {
				topics = list.Elts
			}
			line := fset.PositionFor(call.Pos(), false).Line
			dynamicTopic := false
			for _, expr := range topics {
				id := constant(expr)
				if id == "" {
					dynamicTopic = true
					continue
				}
				site := hit{Service: service, File: path, Line: line, Topic: id}
				if role == "publish" {
					result.Publications = append(result.Publications, site)
				} else {
					result.Subscriptions = append(result.Subscriptions, site)
					if sdk.HandlerArg != nil && len(topics) == 1 {
						reads(call.Args[*sdk.HandlerArg], site, fset, result)
					}
				}
			}
			if dynamicTopic {
				result.Unresolved = append(result.Unresolved, dynamic{service, path, line, "event", role, "dynamic-topic"})
			}
			return true
		})
		return nil
	})
	return result, err
}

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: archguard-go ROOT EVENT_ID | --graph ROOT")
		os.Exit(2)
	}
	graph := os.Args[1] == "--graph"
	root := os.Args[1]
	if graph {
		root = os.Args[2]
	}
	result, err := scan(root)
	if err == nil {
		var output any = result
		if !graph {
			hits := []hit{}
			for _, h := range result.Publications {
				if h.Topic == os.Args[2] {
					hits = append(hits, h)
				}
			}
			output = hits
		}
		err = json.NewEncoder(os.Stdout).Encode(output)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}
