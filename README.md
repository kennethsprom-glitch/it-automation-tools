# IT automation tools for a logistics operation

Hi, I'm Ken Prom. I handle IT for a trucking/logistics company, and these are cleaned-up versions of small tools I built to save the office time. Invoice samples are fake. The QuickBooks fixer also stores the company's active item, term, and class names, and no customer or vendor names.

## Projects

- **[directory-site/](directory-site/)**: a single-file static staff phone directory with search, plus Employees, Departments and Phone numbers views and a detail popup for each person. Plain HTML, CSS and JavaScript, no build step. Open `index.html` in a browser.
- **[quickbooks-iif-fixer/](quickbooks-iif-fixer/)**: **Trinium to GSL IIF Fix** 1.2.0, a Windows app that repairs Trinium QuickBooks IIF invoice exports. It keeps a name only when that name is already an active QuickBooks item, term, or class, and rewrites the rest. The one-file browser version is [quickbooks-iif-fixer/web/Trinium-to-GSL-IIF-Fix.html](quickbooks-iif-fixer/web/Trinium-to-GSL-IIF-Fix.html). What Trinium could fix upstream is in [docs/trinium-source-fixes.md](docs/trinium-source-fixes.md). Download `Trinium-to-GSL-IIF-Fix.exe` from the release named Trinium to GSL IIF Fix on [Releases](https://github.com/kennethsprom-glitch/it-automation-tools/releases). The browser file is also attached to the release tagged `web-v1.0.0`.

## Tech used

HTML, CSS, vanilla JavaScript, Python 3 (standard library, including Tkinter), PyInstaller, pytest, QuickBooks Desktop IIF format.

## License

MIT, see [LICENSE](LICENSE).
