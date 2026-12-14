# Bank SMS Ledger

A personal bank ledger for **Android**, **Windows** and **Linux**. It turns bank SMS messages and statement files into one ledger, with Persian (RTL) text support, reports, and exports. Amounts are stored in **toman**.

> Current version: **2.0.2** (`VERSION`, Android `versionCode 10`). GitHub Actions publishes new versions after the Android and Windows checks pass.

## Features

- **SMS import** — Android reads the SMS inbox or new incoming messages and imports bank transactions only. Recognized one-time passwords and verification messages are rejected before transaction parsing and are not written to logs. On Windows and Linux, paste bank transaction SMS text manually. Duplicate messages are skipped by hash.
- **Manual entry** — add, edit and delete transactions; manage multiple accounts; mark records for review.
- **Statement import** — Excel (`.xlsx`) and bank statement PDF files.
- **Exports** — PDF and multi-sheet Excel reports.
- **Reports** — monthly, savings, category breakdown, and all transactions.
- **Charts** — six-month income/expense bars and an expense-by-category pie chart.
- **Persian text** — Persian and Arabic-Indic digits, Jalali dates, and right-to-left text in the desktop window, its menus, its message boxes and the PDF reports.
- **Extras** — ignored-words filter, Android log viewer and **download log as `.txt`**, dark UI with glass styling on Android.

## Download

Open the [Releases page](https://github.com/sinadaneshmandi-dev/Bank-SMS-Ledger/releases). Version `v2.0.2` has these downloads:

| File | Use |
| --- | --- |
| `BankSmsLedger-v2.0.2.apk` | Android app |
| `BankSmsLedger-linux-v2.0.2.tar.gz` | Linux desktop app |
| `BankSmsLedger-windows-x64-v2.0.2.exe` | Portable app for 64-bit Windows 10 and 11 |

## Install — Windows

Download and run `BankSmsLedger-windows-x64-v2.0.2.exe` from Releases. It is portable and does not require installing Python. The executable is not code-signed, so Windows may show a SmartScreen warning. Download only from this repository's Releases page.

The desktop app can import pasted transaction SMS text, Excel files and PDF statements. It does not read your phone's inbox. Your database and logs are stored under `%LOCALAPPDATA%\BankSmsLedger\`, separate from the executable, so replacing the executable keeps your data.

Windows arranges Persian text itself, so the desktop window, its menus, its message boxes and its PDFs render Persian the way the rest of Windows does. Linux keeps Tk's own shaping.

To build the portable executable from source on Windows, use Python 3.12 x64 and run these commands from the repository root:

```powershell
py -3.12-64 -m pip install -r linux/requirements.txt -r windows/requirements-build.txt
py -3.12-64 windows/build.py
```

The executable appears under `windows/out/dist/`.

## Install — Android

Requirements: Android 8.0+ (API 26).

1. Download `BankSmsLedger-v*.apk` from Releases to your phone.
2. Allow installing unknown apps: **Settings → Security/Privacy → Install unknown apps → Files** (or your browser/file manager) → **Allow**.
3. Open the APK and tap **Install**.
4. In the app menu (`منو`), choose `خواندن پیامک‌های بانکی` and grant SMS permissions when prompted to import transactions from the inbox and enable automatic import.
5. Other options in the app menu:
   - `درج از فایل اکسل` / `درج از PDF صورت حساب` — import statement files.
   - `چسباندن متن پیامک` — paste bank SMS text manually.
   - `لاگ‌ها` → `دریافت فایل لاگ` — export the app log as a text file.

Note: releases are **debug builds** signed by the CI runner. If upgrading from an older version fails with a signature error, uninstall the old app first.

## Install — Linux

Requirements: Python 3.10+, Tkinter (`python3-tk` on Debian/Ubuntu), and the packages in `linux/requirements.txt`.

### From the release tarball

```bash
tar -xzf BankSmsLedger-linux-v2.0.2.tar.gz
cd linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Run `python app.py` **from the `linux/` directory** — the code imports the local `bank_ledger` package.

### From source

```bash
git clone https://github.com/sinadaneshmandi-dev/Bank-SMS-Ledger.git
cd Bank-SMS-Ledger/linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

### Linux usage

- Menus: `عملیات` (add/edit/delete transactions, accounts, Excel/PDF import, SMS text, ignored words), `گزارش` (monthly, savings, category, all), `ابزارها` (logs).
- Tabs: `تراکنشها` (ledger table) and `نمودارها` (charts).
- Sidebar: choose an account or `همه حسابها` (all accounts) with the combobox at the top.

Data and logs are stored under:

```
~/.local/share/bank-sms-ledger/
├── ledger.db
└── log/bank-sms-ledger.log
```

If a statement fails to import, check the log via `ابزارها → نمایش لاگها`.

## Build the Android app from source

You need JDK 17, Android SDK platform 34 and Gradle 8.7:

```bash
gradle :app:assembleDebug --no-daemon
# APK: app/build/outputs/apk/debug/app-debug.apk
```

## Run the APK on Linux without a phone

With [Waydroid](https://waydroid.org/) installed, enable Android on your desktop and install the APK:

```bash
waydroid app install BankSmsLedger-v2.0.2.apk
waydroid app launch com.bankledger.app
```

Waydroid cannot receive real SMS, so paste message text or import Excel/PDF files there.

## Privacy

SMS parsing happens on the device. Android SMS permissions give the app access to message text so it can distinguish transactions from authentication messages; the filter is applied in the app, not by Android. No transaction data is sent anywhere. The app log is local; export it only when you want to share a problem report.

## License

See the repository for license information.
