"""One interactive, read-only Confluence request. No credentials are saved."""
from i18n import tr
import os
import sys
from getpass import getpass

from adr import sync_decision


def window():
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("ArchGuard AI · Confluence")
    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=tr('Atlassian e-posta adresi')).pack(anchor="w")
    email = ttk.Entry(frame, width=54)
    email.pack(fill="x", pady=(4, 12))
    email.insert(0, os.getenv("CONFLUENCE_EMAIL", ""))
    ttk.Label(frame, text=tr('API belirteci · Ctrl+V veya Yapıştır düğmesini kullan')).pack(anchor="w")
    secret = ttk.Entry(frame, show="●", exportselection=False)
    secret.pack(fill="x", pady=6)
    status = ttk.Label(frame, text=tr('Belirteç kaydedilmez.'), wraplength=390)
    status.pack(anchor="w", pady=8)

    def paste():
        secret.focus_set()
        secret.delete(0, "end")
        secret.event_generate("<<Paste>>")

    menu = tk.Menu(root, tearoff=False)
    menu.add_command(label=tr('Yapıştır'), command=paste)
    secret.bind("<Button-3>", lambda event: menu.tk_popup(event.x_root, event.y_root))

    def submit(rovo=False):
        address, token = email.get().strip(), secret.get().strip()
        if not address or not token:
            status.configure(text=tr('E-posta ve belirteç gerekli.'))
            return
        secret.delete(0, "end")
        submit_button.state(["disabled"])
        prepare_button.state(["disabled"])
        status.configure(text=tr('Confluence okunuyor…'))
        root.update_idletasks()
        try:
            if rovo:
                import adr
                from rovo_adr import prepare
                import json
                data = prepare(adr.fetch_page(address, token))
                path = adr.SNAPSHOT.with_name(f"rovo-v{data['version']}.json")
                path.parent.mkdir(exist_ok=True)
                with path.open("x", encoding="utf-8") as output:
                    json.dump(data, output, ensure_ascii=False, indent=2)
                message = tr("Kaynak hazır: lab-local/{0}. Rovo'ya gönderilmedi.", path.name)
            else:
                rule, _ = sync_decision(address, token)
                message = tr('ADR-017 eşitlendi. Sürüm {0}. Pencereyi kapatabilirsin.', rule['version'])
        except (OSError, ValueError) as error:
            status.configure(text=tr('Eşitleme başarısız. {0}', error))
            submit_button.state(["!disabled"])
            prepare_button.state(["!disabled"])
        else:
            status.configure(text=message)

    ttk.Button(frame, text=tr('Yapıştır'), command=paste).pack(side="left")
    submit_button = ttk.Button(frame, text=tr('Eşitle'), command=submit)
    submit_button.pack(side="right")
    prepare_button = ttk.Button(frame, text=tr('Rovo metni hazırla'), command=lambda: submit(True))
    prepare_button.pack(side="right", padx=6)
    root.after(150, secret.focus_force)
    root.mainloop()


def main():
    try:
        email = os.getenv("CONFLUENCE_EMAIL")
        token = os.getenv("CONFLUENCE_API_TOKEN")
        if sys.stdin.isatty():
            email = email or input(tr('Atlassian e-posta adresi: ')).strip()
            token = token or getpass(tr('Confluence API belirteci (gizli): ')).strip()
        rule, changed = sync_decision(email, token)
        print(f"ADR-017 §{rule['section']} · Confluence v{rule['version']} · "
              + (tr('kopya güncellendi') if changed else tr('kopya zaten güncel')))
        return 0
    except (OSError, ValueError, EOFError) as error:
        print(tr('Eşitleme başarısız: {0}', error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    if sys.argv[1:] == ["--window"]:
        window()
        sys.exit(0)
    sys.exit(main())
