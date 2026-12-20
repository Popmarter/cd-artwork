; Inno Setup-script voor CD Artwork. Versie komt van de build: iscc /DAppVersion=0.1.0 installer.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E2B8C1A-4F0D-4B8E-9C35-CDA27A0B5E11}
AppName=CD Artwork
AppVersion={#AppVersion}
AppPublisher=CD Artwork
DefaultDirName={autopf}\CD Artwork
DefaultGroupName=CD Artwork
UninstallDisplayIcon={app}\CD Artwork.exe
OutputDir=dist
OutputBaseFilename=CD-Artwork-{#AppVersion}-setup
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
Source: "dist\CD Artwork\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\CD Artwork"; Filename: "{app}\CD Artwork.exe"
Name: "{autodesktop}\CD Artwork"; Filename: "{app}\CD Artwork.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CD Artwork.exe"; Description: "CD Artwork starten"; Flags: nowait postinstall skipifsilent
