# SmartPDFReader (کتاب‌خوان هوشمند PDF)

کتاب‌خوان دسکتاپ سبک برای **ویندوز و لینوکس** با تمرکز بر مطالعه کتاب‌های فارسی و اسکن‌شده.

## امکانات
- **برش هوشمند صفحه (`C` / `F`):** تقسیم خودکار صفحات بلند یا دوستونی به دو نیمه کنار هم + ویرایشگر بصری خط برش دستی.
- **تم‌ها و فیلترهای مطالعه:** تم‌های کالیبره‌شده روز، Sepia، سبز یشمی، تاریک، قهوه‌ای شب و E-Ink همراه با کنترل نور، کنتراست، نور گرم و وضوح.
- **انتخاب متن و OCR فارسی آفلاین (`X`):** استخراج متن از صفحات اسکن‌شده با `ketab-ocr` (کپی، نقل‌قول یا درج مستقیم در یادداشت).
- **یادداشت‌نویسی راست‌به‌چپ (`N`):** ویرایشگر بومی RichEdit در ویندوز و ادیتور کراس‌پلتفرم در لینوکس، با ذخیره خودکار، تاریخچه، نشانه‌گذاری و خروجی `HTML` / `MD` / `TXT`.
- **هایلایت و خط‌کشی (`M`):** هایلایت، ماژیک، پاک‌کن و ذخیره اختصاصی برای هر کتاب.

---

## نصب و اجرا در لینوکس (Linux)

ابتدا مطمئن شوید `tkinter` سیستم نصب است:

- **Ubuntu / Debian:**
  ```bash
  sudo apt update && sudo apt install -y python3-tk python3-venv
  ```
- **Fedora:**
  ```bash
  sudo dnf install -y python3-tkinter
  ```
- **Arch Linux:**
  ```bash
  sudo pacman -S tk
  ```

سپس پروژه را اجرا کنید:
```bash
chmod +x run_linux.sh
./run_linux.sh
```
یا به‌صورت دستی:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

---

## نصب و اجرا در ویندوز (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

برای ساخت نصاب ویندوز، پس از تولید پوشه `dist\SmartPDFReader` با PyInstaller، فایل `packaging\windows\installer.iss` را با **Inno Setup 6** کامپایل کنید.
