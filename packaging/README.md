# Packaging notes

Two ways to get an "Iridium.exe". Only the first one is supported day to day.

## 1. The signed launcher (what `install.py` / `make_app.py` build)

Windows 11 Smart App Control refuses to run programs that are not code-signed by a trusted publisher.
Iridium is not signed, so `make_app.py` does not build a new program at all. It copies the official
`pythonw.exe` from your Python installation (signed by the Python Software Foundation) into the app
folder under the name `Iridium.exe`, together with the signed runtime DLLs (`python3xx.dll`,
`python3.dll`, `vcruntime140*.dll`). Copying and renaming does not change a file's contents, so the
signature stays valid and Smart App Control treats it exactly like the pythonw.exe it already trusts.

Two text files tell that copy of Python what to do:

* `Iridium._pth` (and `python3xx._pth`, same content): the folders of the Python standard library plus
  the app folder, and `import site`. Python reads a `._pth` file named after the executable next to it,
  and when one exists it uses only those folders and treats the app folder as its "prefix".
* `iridium_app.pth` (in the app folder and in `Lib\site-packages`): one line, `import iridium_launcher`.
  Python's `site` module runs `import` lines found in `.pth` files inside the prefix, which is how the
  launcher starts without any command line.

`iridium_launcher.py` then starts the dashboard server on 127.0.0.1, opens your browser, and ends itself
when you press Quit in Settings or ten minutes after the last browser tab was closed. It writes what it
does to `data\launcher.log`, since a windowless program has nowhere else to say it.

Limits to know about:

* `Iridium.exe` keeps the Python icon. Replacing it would rewrite the file and break the signature.
  The Desktop shortcut carries the Iridium logo instead.
* The `._pth` files point at your Python installation by absolute path. Re-run `make_app.py` after
  updating or reinstalling Python.
* The Microsoft Store edition of Python cannot be copied out of its protected folder; there
  `make_app.py` makes a Desktop shortcut that runs `pythonw` with the launcher instead.
* Nothing is downloaded and no third-party package is needed: Iridium runs on the standard library.

## 2. PyInstaller build (only with a code-signing certificate)

`Iridium.spec` and `build-windows.yml` build a conventional single-folder application. The result is
unsigned, and Smart App Control will block it unless you sign it (a certificate from a public CA, or
Azure Trusted Signing) or turn Smart App Control off, which is not recommended. Keep the signed-launcher
route unless you have a certificate.
