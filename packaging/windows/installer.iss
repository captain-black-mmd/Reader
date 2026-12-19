[Setup]
AppId={{8C9E5A21-4F73-4D6B-9E12-7A3B5C1D2E90}
AppName=کتاب‌خوان هوشمند PDF
AppVersion=1.0.0
AppPublisher=SmartPDFReader
DefaultDirName={autopf}\SmartPDFReader
DefaultGroupName=کتاب‌خوان هوشمند PDF
UninstallDisplayIcon={app}\SmartPDFReader.exe
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\installer_output
OutputBaseFilename=SmartPDFReader_Setup
SetupIconFile=..\..\app.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
DisableProgramGroupPage=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "ساخت میانبر روی دسکتاپ (Desktop Shortcut)"; GroupDescription: "گزینه‌های اضافه:"
Name: "contextmenu"; Description: "اضافه کردن «باز کردن با کتاب‌خوان هوشمند» به کلیک راست فایل‌های PDF"; GroupDescription: "گزینه‌های اضافه:"

[Files]
Source: "..\..\dist\SmartPDFReader\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\کتاب‌خوان هوشمند PDF"; Filename: "{app}\SmartPDFReader.exe"
Name: "{group}\حذف کتاب‌خوان هوشمند PDF"; Filename: "{uninstallexe}"
Name: "{autodesktop}\کتاب‌خوان هوشمند PDF"; Filename: "{app}\SmartPDFReader.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SmartPDFReader"; ValueType: string; ValueName: ""; ValueData: "باز کردن با کتاب‌خوان هوشمند PDF"; Tasks: contextmenu; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SmartPDFReader"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\SmartPDFReader.exe"",0"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\SmartPDFReader\command"; ValueType: string; ValueName: ""; ValueData: """{app}\SmartPDFReader.exe"" ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\SmartPDFReader.exe"; Description: "اجرای کتاب‌خوان هوشمند PDF پس از پایان نصب"; Flags: nowait postinstall skipifsilent
