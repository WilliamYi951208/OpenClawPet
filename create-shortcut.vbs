Set WshShell = CreateObject("WScript.Shell")
Set lnk = WshShell.CreateShortcut(WshShell.SpecialFolders("Desktop") & "\OpenClaw Pet.lnk")
lnk.TargetPath = "G:\OpenClawPet\openclaw-pet.vbs"
lnk.WorkingDirectory = "G:\OpenClawPet"
lnk.IconLocation = "G:\OpenClawPet\openclaw-pet.ico, 0"
lnk.Description = "OpenClaw Desktop Pet"
lnk.Save
WScript.Echo "Shortcut created on Desktop!"
