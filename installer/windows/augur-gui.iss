; Augur GUI — Windows installer (per-user, no administrator rights needed)
; Build: ISCC /DAppVersion=0.4.0 installer\windows\augur-gui.iss
; Expects: dist\AugurGUI\ (PyInstaller one-folder app) and installer\windows\engine\augur-engine.tar.gz

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define EngineDistro "AugurGUI"

[Setup]
AppId={{6F1C2A8E-4B7D-4E15-9C3A-2D8B5E7F9A10}
AppName=Augur GUI
AppVersion={#AppVersion}
AppPublisher=Augur GUI project
DefaultDirName={autopf}\AugurGUI
DefaultGroupName=Augur GUI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=AugurGUI-{#AppVersion}-Windows-x64-Setup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
UninstallDisplayName=Augur GUI
UninstallDisplayIcon={app}\AugurGUI.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\AugurGUI\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "engine\augur-engine.tar.gz"; DestDir: "{app}\engine"; Flags: nocompression ignoreversion
Source: "..\..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Augur GUI"; Filename: "{app}\AugurGUI.exe"
Name: "{autodesktop}\Augur GUI"; Filename: "{app}\AugurGUI.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AugurGUI.exe"; Description: "Open Augur GUI"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\wsl.exe"; Parameters: "--unregister {#EngineDistro}"; Flags: runhidden; RunOnceId: "UnregisterEngine"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\AugurGUI\wsl"

[Code]
function WslReady(): Boolean;
var
  rc: Integer;
begin
  Result := FileExists(ExpandConstant('{sys}\wsl.exe')) and
            Exec(ExpandConstant('{sys}\wsl.exe'), '--status', '', SW_HIDE, ewWaitUntilTerminated, rc) and
            (rc = 0);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  rc: Integer;
  dest: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  if not WslReady() then
  begin
    SuppressibleMsgBox('Augur GUI is installed, but WSL (Windows Subsystem for Linux) is not enabled, ' +
      'so the Augur engine could not be set up yet.' + #13#10#13#10 +
      'Ask your IT staff to run this once in an administrator terminal and restart the computer:' + #13#10#13#10 +
      '    wsl --install --no-distribution' + #13#10#13#10 +
      'Then open Augur GUI and choose Settings > Set up Augur engine (WSL).',
      mbInformation, MB_OK, IDOK);
    exit;
  end;
  WizardForm.StatusLabel.Caption := 'Setting up the Augur engine (WSL) — this can take a few minutes...';
  dest := ExpandConstant('{localappdata}\AugurGUI\wsl');
  ForceDirectories(dest);
  { replace an older engine; user data lives on the Windows side and is not touched }
  Exec(ExpandConstant('{sys}\wsl.exe'), '--unregister {#EngineDistro}', '', SW_HIDE, ewWaitUntilTerminated, rc);
  if not Exec(ExpandConstant('{sys}\wsl.exe'),
              '--import {#EngineDistro} "' + dest + '" "' + ExpandConstant('{app}\engine\augur-engine.tar.gz') + '"',
              '', SW_HIDE, ewWaitUntilTerminated, rc) or (rc <> 0) then
    SuppressibleMsgBox('The Augur engine could not be set up (code ' + IntToStr(rc) + '). ' +
      'Open Augur GUI and choose Settings > Set up Augur engine (WSL) to try again.',
      mbError, MB_OK, IDOK);
end;
