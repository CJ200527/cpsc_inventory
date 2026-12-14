; cpsc_staff_setup.iss — per-user setup for staff PCs.
;
; Installs the green staff launcher (CPSC Staff Inventory.exe) into
; %LOCALAPPDATA%. The install asks NOTHING: the launcher finds the director
; PC on the network by itself (port 5027 sweep), remembers the address in
; server-detected.txt beside the exe and re-searches when it changes.
;
; No admin rights needed. Needs only the launcher binaries in staff\dist
; (built by staff_launcher\build_staff_launcher.bat with the in-box csc):
;   CPSC Staff Inventory.exe   (staff launcher with automatic discovery)
;   staff_app.ico
;
; Build:  "C:\Program Files\Inno Setup 7\ISCC.exe" installer\cpsc_staff_setup.iss
; Output: installer\Output\CPSC Production Office Inventory System Staff Setup.exe

#define AppName "CPSC Production Office Inventory System (Staff)"
#define AppPublisher "VALDEHUEZA, CJ"
#define StaffDist "staff\dist"

[Setup]
AppId={{7C1E2B5A-3D64-4F8E-B2A9-5C0F1D8E46B3}
AppName={#AppName}
AppVersion=1.1
AppVerName={#AppName} 1.1
AppPublisher={#AppPublisher}
VersionInfoVersion=1.1.0.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\CPSC Production Office Inventory System (Staff)
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#StaffDist}\staff_app.ico
UninstallDisplayName={#AppPublisher} - {#AppName}
UninstallDisplayIcon={app}\staff_app.ico
OutputDir=Output
OutputBaseFilename=CPSC Production Office Inventory System Staff Setup
Compression=lzma2/ultra64
SolidCompression=yes
RestartIfNeededByRun=no
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#StaffDist}\CPSC Staff Inventory.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StaffDist}\staff_app.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\CPSC Production Office Inventory System (Staff)"; \
    Filename: "{app}\CPSC Staff Inventory.exe"; \
    WorkingDir: "{app}"; \
    IconFilename: "{app}\staff_app.ico"; \
    Comment: "Open the CPSC inventory on this staff PC"
Name: "{group}\CPSC Production Office Inventory System (Staff)"; \
    Filename: "{app}\CPSC Staff Inventory.exe"; \
    WorkingDir: "{app}"; \
    IconFilename: "{app}\staff_app.ico"; \
    Comment: "Open the CPSC inventory on this staff PC"
Name: "{group}\Uninstall CPSC Production Office Inventory System (Staff)"; \
    Filename: "{uninstallexe}"

[Run]
Filename: "{app}\CPSC Staff Inventory.exe"; \
    Description: "Open the staff launcher"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; server-detected.txt / server-address.txt are runtime files, not in the
; install log.
Type: filesandordirs; Name: "{app}"
