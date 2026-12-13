# Bank SMS Ledger

A personal bank ledger for **Android** and **Linux**. It turns bank SMS messages and statement files into one ledger, with Persian (RTL) text support, reports, and exports. Amounts are stored in **toman**.

> Current version: **2.0.0** (`VERSION`, Android `versionCode 8`). Releases are published automatically when `VERSION` changes and is not already released.

## Features

- **SMS import** — reads the SMS inbox or new incoming messages; parses Persian/Arabic-Indic digits, Jalali dates, credit/debit keywords, known bank names, and printed balances. Duplicate messages are skipped by hash.
- **Manual entry** — add, edit and delete transactions; manage multiple accounts; mark records for review.
- **Statement import** — Excel (`.xlsx`) and bank statement PDF files.
- **Exports** — PDF and multi-sheet Excel reports.
- **Reports** — monthly, savings, category breakdown, and all transactions.
- **Charts** — six-month income/expense bars and an expense-by-category pie chart.
- **Extras** — ignored-words filter, Android log viewer and **download log as `.txt`**, dark UI with glass styling on Android.

## Download

Open the [Releases page](https://github.com/sinadaneshmandi-dev/Bank-SMS-Ledger/releases). The latest release (`v2.0.0`) contains:

| File | Use |
| --- | --- |
| `BankSmsLedger-v2.0.0.apk` | Android app |
| `BankSmsLedger-linux-v2.0.0.tar.gz` | Linux desktop app |

## Install — Android

Requirements: Android 8.0+ (API 26).

1. Download `BankSmsLedger-v*.apk` from Releases to your phone.
2. Allow installing unknown apps: **Settings → Security/Privacy → Install unknown apps → Files** (or your browser/file manager) → **Allow**.
3. Open the APK and tap **Install**.
4. First launch: grant **Read SMS** and **Receive SMS** permissions when asked.
5. In the app menu (`منو`):
   - `خواندن پیامک‌های بانکی` — import existing bank SMS from the inbox.
   - `درج از فایل اکسل` / `درج از PDF صورت حساب` — import statement files.
   - `چسباندن متن پیامک` — paste bank SMS text manually.
   - `لاگ‌ها` → `دریافت فایل لاگ` — export the app log as a text file.

Note: releases are **debug builds** signed by the CI runner. If upgrading from an older version fails with a signature error, uninstall the old app first.

## Install — Linux

Requirements: Python 3.10+, Tkinter (`python3-tk` on Debian/Ubuntu), and the packages in `linux/requirements.txt`.

### From the release tarball

```bash
tar -xzf BankSmsLedger-linux-v2.0.0.tar.gz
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
waydroid app install BankSmsLedger-v2.0.0.apk
waydroid app launch com.bankledger.app
```

Waydroid cannot receive real SMS, so paste message text or import Excel/PDF files there.

## Privacy

SMS parsing happens on the device. No transaction data is sent anywhere. The app log is local; export it only when you want to share a problem report.

## License

See the repository for license information.
