; Inno Setup-script voor CD-Artwork-Scanner. Versie komt van de build: iscc /DAppVersion=0.1.0 installer.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E2B8C1A-4F0D-4B8E-9C35-CDA27A0B5E11}
AppName=CD-Artwork-Scanner
AppVersion={#AppVersion}
AppPublisher=CD-Artwork-Scanner
DefaultDirName={autopf}\CD-Artwork-Scanner
DefaultGroupName=CD-Artwork-Scanner
UninstallDisplayIcon={app}\CD-Artwork-Scanner.exe
OutputDir=dist
OutputBaseFilename=CD-Artwork-Scanner-{#AppVersion}-setup
SetupIconFile=assets\cdartwork.ico
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "dutch"; MessagesFile: "compiler:Languages\Dutch.isl"

[Tasks]
Name: "desktopicon"; Description: "Snelkoppeling op het bureaublad"; GroupDescription: "Extra:"

[Files]
Source: "dist\CD-Artwork-Scanner\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\CD-Artwork-Scanner"; Filename: "{app}\CD-Artwork-Scanner.exe"
Name: "{autodesktop}\CD-Artwork-Scanner"; Filename: "{app}\CD-Artwork-Scanner.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CD-Artwork-Scanner.exe"; Description: "CD-Artwork-Scanner starten"; Flags: nowait postinstall skipifsilent
