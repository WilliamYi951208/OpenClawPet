Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "G:\OpenClawPet"
WshShell.Run "pythonw -m openclaw_pet.main", 0, False
