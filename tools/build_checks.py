"""Offline builds for ArchGuard's bundled fixtures. Never takes a customer source path."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".ci-bin"
WIN = os.name == "nt"
EXE = ".exe" if WIN else ""
TARGET = "x86_64-pc-windows-gnu"


def environment():
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "HOME",
               "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
               "JAVA_HOME", "LANG", "LC_ALL", "SYSTEMDRIVE", "ARCHGUARD_BROWSER"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               GOPROXY="off", GOSUMDB="off", GOTOOLCHAIN="local", GOWORK="off", GOENV="off",
               GOCACHE=str(BIN / "go-cache"), CGO_ENABLED="0", NPM_CONFIG_OFFLINE="true",
               NPM_CONFIG_AUDIT="false", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    if WIN:
        rust = BIN / "rust-toolchain"
        env["PATH"] = os.pathsep.join([str(rust / "bin"), str(rust / "lib/rustlib" / TARGET / "bin/self-contained"),
                                       env.get("PATH", "")])
    return env


def command(*args, cwd=ROOT, timeout=120):
    proc = subprocess.run(args, cwd=cwd, capture_output=True, env=environment(), timeout=timeout)
    if proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, args, output=proc.stdout, stderr=proc.stderr)
    return proc.stdout.decode("utf-8", errors="replace").strip()


def go():
    local = BIN / "go/bin" / ("go" + EXE)
    return local if local.is_file() else "go"


def product(name):
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        if name == "go":
            output = dest / ("archguard-go" + EXE)
            command(go(), "build", "-trimpath", "-o", output, "go-producer/main.go", timeout=240)
            if not (BIN / output.name).is_file():
                raise ValueError("missing installed Go scanner")
            for folder in ("examples/producers", "examples/multilang/go"):
                if command(output, "--graph", folder) != command(BIN / output.name, "--graph", folder):
                    raise ValueError("Go scanner outputs differ")
        elif name == "java":
            from java_analysis import compiler
            output = dest / "ServiceScanner.class"
            command(compiler() or "javac", "-proc:none", "-encoding", "UTF-8", "-d", dest,
                    ROOT / "java-analyzer/ServiceScanner.java")
        elif name == "jira":
            output = dest / "app.js"
            script = "require('esbuild').buildSync({entryPoints:['src/page.js'],bundle:true,minify:true,outfile:process.argv[1]})"
            command("node", "-e", script, output, cwd=ROOT / "jira-graph")
        else:
            raise ValueError("unknown build")
        if not output.stat().st_size:
            raise ValueError("empty artifact")
        return {"artifactBytes": output.stat().st_size}


def money(language, source, after):
    """Compile the unmodified example file against a minimal, deterministic local dependency."""
    package = "contracts" if after else "reporting"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        code = work / ("run" + EXE)

        def run(*argv):
            return command(*argv, cwd=work)

        def write(path, text):
            file = work / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf8")

        if language == "python":
            shutil.copytree(source / "py", work / "py")
            write("main.py", """import sys
sys.path.insert(0,'py')
from contracts.money import Money
from invoice.totals import total
print(total([Money(15,'TRY'),Money(10,'TRY')]).cents)
""")
            result = run(sys.executable, "-I", "-B", "main.py")
        elif language == "typescript":
            shutil.copyfile(source / "ts/invoice/total.ts", work / "total.ts")
            write("money.d.ts", 'declare module "@pilot/' + package + '-money" { export interface Money {cents:number} }')
            write("main.ts", "import {cents} from './total'; console.log(cents({cents:25}));")
            run("node", ROOT / "node_modules/typescript/bin/tsc", "--strict", "--noEmitOnError",
                "--target", "es2020", "--module", "commonjs", "main.ts", "money.d.ts")
            result = run("node", "main.js")
        elif language == "go":
            write("go.mod", "module pilot.local\n\ngo 1.21\n")
            write(package + "/money/money.go", "package money\ntype Money struct{Cents int64}\n")
            shutil.copytree(source / "go/invoice", work / "invoice")
            write("main.go", 'package main\nimport ("fmt"; "pilot.local/invoice"; "pilot.local/' + package +
                  '/money")\nfunc main(){fmt.Println(invoice.Cents(money.Money{Cents:25}))}\n')
            run(go(), "build", "-trimpath", "-o", code, ".")
            result = run(code)
        elif language == "java":
            from java_analysis import compiler
            javac = compiler()
            if not javac:
                raise FileNotFoundError("javac")
            write("Money.java", f"package pilot.{package}; public record Money(long cents) {{}}")
            write("Main.java", "public class Main {public static void main(String[] args){"
                  "System.out.println(new pilot.invoice.Total().cents(new pilot." + package + ".Money(25)));}}")
            run(javac, "-proc:none", "-d", work, "Money.java", "Main.java", source / "java/invoice/Total.java")
            result = run(javac.with_name("java" + javac.suffix), "-cp", work, "Main")
        elif language == "csharp":
            ns = "Pilot." + package.title() + ".Money"
            write("Main.cs", "namespace " + ns + " {public class Amount { public long Cents; }} "
                  "class Program {static void Main(){ System.Console.WriteLine(new Invoice.Total().Cents(new "
                  + ns + ".Amount {Cents=25}));}}")
            if WIN and (BIN / "roslyn/csc.exe").is_file():
                run(BIN / "roslyn/csc.exe", "/nologo", "/out:run.exe", "Main.cs", source / "cs/invoice/Total.cs")
                result = run(work / "run.exe")
            else:
                shutil.copyfile(source / "cs/invoice/Total.cs", work / "Total.cs")
                write("NuGet.Config", "<configuration><packageSources><clear/></packageSources></configuration>")
                write("Check.csproj", '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
                      '<TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>')
                run("dotnet", "build", "--disable-build-servers", "--configfile", "NuGet.Config")
                result = run("dotnet", "bin/Debug/net8.0/Check.dll")
        elif language == "rust":
            shutil.copyfile(source / "rust/invoice/total.rs", work / "total.rs")
            write("main.rs", "mod " + package + " {pub mod money {pub struct Money {pub cents:i64}}}\n"
                  'include!("total.rs"); fn main(){println!("{}",cents(&Amount{cents:25}));}')
            rust = BIN / "rust-toolchain/bin/rustc.exe"
            flags = [rust, "-C", "link-self-contained=yes"] if WIN and rust.is_file() else ["rustc"]
            run(*flags, "--edition=2021", "main.rs", "-o", code)
            result = run(code)
        else:
            raise ValueError("unknown language")
        if result != "25":
            raise ValueError("fixture output mismatch")
        return result
