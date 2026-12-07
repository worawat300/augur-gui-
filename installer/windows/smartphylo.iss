; SmartPhylo — Windows installer (SmartPhylo Build + SmartPhylo View; per-user, no administrator rights needed)
; Build: ISCC /DAppVersion=0.5.0 installer\windows\smartphylo.iss
; Expects: dist\SmartPhyloBuild\ (PyInstaller one-folder app) and installer\windows\engine\augur-engine.tar.gz

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define EngineDistro "SmartPhylo"
#define OldDistro "AugurGUI"
#define Assets "{app}\_internal\smartphylo_build\assets"

[Setup]
AppId={{3B9D5C71-8E2A-4F60-A1D4-7C5E9B2F8A33}
AppName=SmartPhylo
AppVersion={#AppVersion}
AppPublisher=SmartPhylo project
DefaultDirName={autopf}\SmartPhylo
DefaultGroupName=SmartPhylo
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=SmartPhylo-{#AppVersion}-Windows-x64-Setup
SetupIconFile=..\..\smartphylo_build\assets\icons\build.ico
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
UninstallDisplayName=SmartPhylo
UninstallDisplayIcon={app}\SmartPhyloBuild.exe

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcuts (SmartPhylo Build and SmartPhylo View)"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\SmartPhyloBuild\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "engine\augur-engine.tar.gz"; DestDir: "{app}\engine"; Flags: nocompression ignoreversion
Source: "..\..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\SmartPhylo Build"; Filename: "{app}\SmartPhyloBuild.exe"
Name: "{autoprograms}\SmartPhylo View"; Filename: "{#Assets}\SmartPhylo.html"; IconFilename: "{#Assets}\icons\view.ico"
Name: "{autodesktop}\SmartPhylo Build"; Filename: "{app}\SmartPhyloBuild.exe"; Tasks: desktopicon
Name: "{autodesktop}\SmartPhylo View"; Filename: "{#Assets}\SmartPhylo.html"; IconFilename: "{#Assets}\icons\view.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\SmartPhyloBuild.exe"; Description: "Open SmartPhylo Build"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\wsl.exe"; Parameters: "--unregister {#EngineDistro}"; Flags: runhidden; RunOnceId: "UnregisterEngine"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\SmartPhylo\wsl"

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
    SuppressibleMsgBox('SmartPhylo is installed, but WSL (Windows Subsystem for Linux) is not enabled, ' +
      'so the Augur engine could not be set up yet.' + #13#10#13#10 +
      'Ask your IT staff to run this once in an administrator terminal and restart the computer:' + #13#10#13#10 +
      '    wsl --install --no-distribution' + #13#10#13#10 +
      'Then open SmartPhylo Build and choose Settings > Set up Augur engine (WSL).',
      mbInformation, MB_OK, IDOK);
    exit;
  end;
  WizardForm.StatusLabel.Caption := 'Setting up the Augur engine (WSL) — this can take a few minutes...';
  dest := ExpandConstant('{localappdata}\SmartPhylo\wsl');
  ForceDirectories(dest);
  { replace an older engine (also the one from Augur GUI 0.4); user data lives on the Windows side and is not touched }
  Exec(ExpandConstant('{sys}\wsl.exe'), '--unregister {#EngineDistro}', '', SW_HIDE, ewWaitUntilTerminated, rc);
  Exec(ExpandConstant('{sys}\wsl.exe'), '--unregister {#OldDistro}', '', SW_HIDE, ewWaitUntilTerminated, rc);
  if not Exec(ExpandConstant('{sys}\wsl.exe'),
              '--import {#EngineDistro} "' + dest + '" "' + ExpandConstant('{app}\engine\augur-engine.tar.gz') + '"',
              '', SW_HIDE, ewWaitUntilTerminated, rc) or (rc <> 0) then
    SuppressibleMsgBox('The Augur engine could not be set up (code ' + IntToStr(rc) + '). ' +
      'Open SmartPhylo Build and choose Settings > Set up Augur engine (WSL) to try again.',
      mbError, MB_OK, IDOK);
end;
