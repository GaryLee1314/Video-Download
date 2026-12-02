' 静默无窗口启动脚本
Dim WshShell, fso, projectDir
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' 获取当前脚本所在目录
projectDir = fso.GetParentFolderName(WScript.ScriptFullName)

' 调用桌面快捷方式对应的 pythonw.exe 运行 launcher.py
WshShell.Run Chr(34) & projectDir & "\.venv\Scripts\pythonw.exe" & Chr(34) & " " & Chr(34) & projectDir & "\launcher.py" & Chr(34), 0, False

Set WshShell = Nothing
Set fso = Nothing
