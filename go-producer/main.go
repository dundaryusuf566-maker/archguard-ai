// Scan direct calls to the pilot event publisher in production Go source.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

const eventsPackage = "example.com/archguard/pilot/events"

type hit struct {
	Service string `json:"service"`
	File    string `json:"file"`
	Line    int    `json:"line"`
}

func scan(root, event string) ([]hit, error) {
	hits := []hit{}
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
		file, err := parser.ParseFile(fset, path, nil, 0)
		if err != nil {
			return err
		}
		aliases := map[string]bool{}
		for _, imp := range file.Imports {
			pkg, _ := strconv.Unquote(imp.Path.Value)
			if pkg == eventsPackage {
				name := "events"
				if imp.Name != nil {
					name = imp.Name.Name
				}
				aliases[name] = true
			}
		}
		relative, err := filepath.Rel(root, path)
		if err != nil {
			return err
		}
		service, _, _ := strings.Cut(filepath.ToSlash(relative), "/")
		ast.Inspect(file, func(node ast.Node) bool {
			call, ok := node.(*ast.CallExpr)
			if !ok || len(call.Args) != 2 {
				return true
			}
			sel, ok := call.Fun.(*ast.SelectorExpr)
			if !ok || sel.Sel.Name != "Publish" {
				return true
			}
			pkg, ok := sel.X.(*ast.Ident)
			if !ok || pkg.Obj != nil || !aliases[pkg.Name] {
				return true
			}
			arg, ok := call.Args[0].(*ast.BasicLit)
			if ok && arg.Kind == token.STRING {
				id, _ := strconv.Unquote(arg.Value)
				if id == event {
					hits = append(hits, hit{service, path, fset.PositionFor(call.Pos(), false).Line})
				}
			}
			return true
		})
		return nil
	})
	return hits, err
}

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: archguard-go PRODUCERS EVENT_ID")
		os.Exit(2)
	}
	hits, err := scan(os.Args[1], os.Args[2])
	if err == nil {
		err = json.NewEncoder(os.Stdout).Encode(hits)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
}
