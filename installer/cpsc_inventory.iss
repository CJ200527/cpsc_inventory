; cpsc_inventory.iss — CPSC Production Office Inventory System installer.
;
; Ships the whole runtime built by installer\build_bundle.py:
;   {app}\python  embedded Python 3.14 + flask/waitress/Pillow/openpyxl
;   {app}\app     the Flask application (SQLite engine, launcher.py)
;   data DB       {commonappdata}\CPSC Production Office Inventory System\data\cpsc.db, or
;                 {localappdata}\CPSC Production Office Inventory System\data\cpsc.db in per-user mode
;
; The app never needs Python, MySQL, XAMPP or internet on the target PC.
; Build:  "C:\Program Files\Inno Setup 7\ISCC.exe" installer\cpsc_inventory.iss

#define AppName "CPSC Production Office Inventory System"
#define AppPublisher "VALDEHUEZA, CJ"
#define AppVersion "1.0"
#define BundleDir "build\CPSC Inventory"

[Setup]
AppId={{2F5ED38E-7C9B-4B6E-9E54-3AD2BC0F71A6}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
DefaultDirName={autopf}\CPSC Production Office Inventory System
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#BundleDir}\app\static\img\cpsc_app.ico
UninstallDisplayName={#AppPublisher} - {#AppName}
UninstallDisplayIcon={app}\app\static\img\cpsc_app.ico
OutputDir=Output
OutputBaseFilename=CPSC Production Office Inventory System Setup
Compression=lzma2/ultra64
SolidCompression=yes
LZMANumBlockThreads=4
RestartIfNeededByRun=no
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Dirs]
; Per-user write access: staff PCs open the app as ordinary users. The
; launcher writes instance\ (session key, theme), logs\ and backups\db\.
Name: "{app}\app\instance"; Permissions: users-modify
Name: "{app}\app\logs"; Permissions: users-modify
Name: "{app}\app\backups"; Permissions: users-modify
; The live database lives outside the program folder so it survives
; reinstall and uninstall.
Name: "{commonappdata}\CPSC Production Office Inventory System\data"; Permissions: users-modify; Check: IsAdminInstallMode
Name: "{localappdata}\CPSC Production Office Inventory System\data"; Check: not IsAdminInstallMode

[Files]
Source: "{#BundleDir}\python\*"; DestDir: "{app}\python"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#BundleDir}\app\*"; DestDir: "{app}\app"; \
    Excludes: "deploy.ini,instance\*,logs\*,backups\*,__pycache__\*,*.pyc"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
; Clean two-account database: Admin / Admin@123456, Staff / Staff@123456.
; Never overwritten (onlyifdoesntexist) and never removed on uninstall.
Source: "{#BundleDir}\seed\cpsc.db"; DestDir: "{commonappdata}\CPSC Production Office Inventory System\data"; \
    DestName: "cpsc.db"; Flags: onlyifdoesntexist uninsneveruninstall; \
    Check: IsAdminInstallMode
Source: "{#BundleDir}\seed\cpsc.db"; DestDir: "{localappdata}\CPSC Production Office Inventory System\data"; \
    DestName: "cpsc.db"; Flags: onlyifdoesntexist uninsneveruninstall; \
    Check: not IsAdminInstallMode

[Icons]
Name: "{autodesktop}\CPSC Production Office Inventory System"; \
    Filename: "{app}\python\pythonw.exe"; \
    Parameters: """{app}\app\scripts\launcher.py"""; \
    WorkingDir: "{app}\app"; \
    IconFilename: "{app}\app\static\img\cpsc_app.ico"; \
    Comment: "CPSC Production Office Inventory System"
Name: "{group}\CPSC Production Office Inventory System"; \
    Filename: "{app}\python\pythonw.exe"; \
    Parameters: """{app}\app\scripts\launcher.py"""; \
    WorkingDir: "{app}\app"; \
    IconFilename: "{app}\app\static\img\cpsc_app.ico"; \
    Comment: "CPSC Production Office Inventory System"
Name: "{group}\Uninstall CPSC Production Office Inventory System"; \
    Filename: "{uninstallexe}"

[Run]
Filename: "{app}\python\pythonw.exe"; \
    Parameters: """{app}\app\scripts\launcher.py"""; \
    WorkingDir: "{app}\app"; \
    Description: "Launch CPSC Production Office Inventory System"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Runtime state the app creates on first launch (session key, theme, logs,
; backups, __pycache__) is not in the install log, so remove the tree.
; The live database sits outside {app} and is never touched.
Type: filesandordirs; Name: "{app}"

[Code]
const
  FirewallRule = 'CPSC Inventory 5027';

function DataDir: String;
begin
  if IsAdminInstallMode then
    Result := ExpandConstant('{commonappdata}\CPSC Production Office Inventory System\data')
  else
    Result := ExpandConstant('{localappdata}\CPSC Production Office Inventory System\data');
end;

procedure WriteDeployIni();
var
  Lines: TStringList;
begin
  Lines := TStringList.Create;
  try
    Lines.Add('; written by the CPSC Production Office Inventory System setup -');
    Lines.Add('; points the launcher at the SQLite database in the protected data folder.');
    Lines.Add('[deploy]');
    Lines.Add('engine = sqlite');
    Lines.Add('db_path = ' + DataDir + '\cpsc.db');
    Lines.SaveToFile(ExpandConstant('{app}\app\deploy.ini'));
  finally
    Lines.Free;
  end;
end;

procedure FirewallDelete();
var
  ResultCode: Integer;
begin
  Exec('netsh', 'advfirewall firewall delete rule name="' + FirewallRule + '"',
       '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure FirewallAdd();
var
  ResultCode: Integer;
begin
  Exec('netsh', 'advfirewall firewall add rule name="' + FirewallRule +
       '" dir=in action=allow protocol=TCP localport=5027',
       '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteDeployIni();
    // Replace any previous rule so reinstalls never stack duplicates.
    FirewallDelete();
    FirewallAdd();
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    FirewallDelete();
end;
