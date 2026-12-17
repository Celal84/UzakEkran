"""Windows exe'sine sürüm bilgisi gömmek için PyInstaller sürüm dosyası üretir."""
import sys

v = sys.argv[1]
a, b, c = (int(x) for x in v.split("."))
print(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({a},{b},{c},0), prodvers=({a},{b},{c},0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('041F04B0', [
    StringStruct('CompanyName', 'Celal Cingöz'),
    StringStruct('FileDescription', 'Uzak Ekran - iPhone ile bilgisayar kontrolü'),
    StringStruct('FileVersion', '{v}'),
    StringStruct('InternalName', 'UzakEkran'),
    StringStruct('OriginalFilename', 'UzakEkran_v{v}.exe'),
    StringStruct('ProductName', 'Uzak Ekran'),
    StringStruct('ProductVersion', '{v}')])]),
  VarFileInfo([VarStruct('Translation', [1055, 1200])])]
)""")
