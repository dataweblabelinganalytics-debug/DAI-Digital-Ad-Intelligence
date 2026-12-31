# DAI ko doosre Windows PC par chalana

Ek time par sirf ek PC par QC ya processing karo. Owner se confirm karo ki yehi latest export hai. Owner ka laptop edits se free rahe. Sirf authorized GitHub account se sign in karo. Repository private hai.

1. Windows x64 par Git for Windows, Python 3.12 x64 (py launcher ke saath), Microsoft Visual C++ x64 runtime aur FFmpeg with ffprobe install karo. FFmpeg bin ko PATH mein rakho. Naye PowerShell mein check karo.

```powershell
git --version
py -3.12 --version
ffmpeg -version
ffprobe -version
git clone https://github.com/dataweblabelinganalytics-debug/DAI-Digital-Ad-Intelligence.git DAI
Set-Location DAI
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\setup.ps1 -DownloadModel
```

Setup local .venv banata hai aur dependencies install karta hai. Model ke liye internet chahiye. Exact weights owner se offline mile hain toh pehle work\models\large-v3 mein copy karo aur sirf `.\setup.ps1` chalao. Config aur Excel copy sirf absent hone par banti hain. Credentials blank rakho. [Hardware checks](HARDWARE_SETUP.md).

2. [Private handoff](https://github.com/dataweblabelinganalytics-debug/DAI-Digital-Ad-Intelligence/releases/tag/dai-handoff-20261231) se dono assets .dai aur .sha256 download karo. Source ZIP ka use mat karo. Neeche Downloads default folder hai. Agar naya backup diya gaya ho toh uska exact naam use karo. Key owner se alag secure channel par lo.

```powershell
$pkg = Join-Path $HOME 'Downloads\DAI-20261231-180458-8145c7d9.dai'
.\restore_database.ps1 -Package $pkg
```

Key hidden prompt mein paste karo. Verified restore aur Selected aane par hi aage badho. Pehli baar restore selected profile banata hai. Same package ko dubara restore karne ki zaroorat nahi hai.

3. [Video guide](VIDEO_IMPORT_GUIDE.md) se originals copy karo. Server band rakhkar checks chalao. Agar check fail ho toh mismatch fix karo. Historical Missing entry expected hai.

```powershell
.\verify_environment.ps1
.\.venv\Scripts\python.exe -m pip check
.\start.ps1
```

4. Terminal khula rakho. Browser mein [DAI](http://127.0.0.1:8011/) kholo. Recordings aur Import health mein associations check karo. Logging mein existing jobs aur QC queue ko [handoff report](GITHUB_MIGRATION_REPORT.md) se milao. Sirf verified recording ke eligible PAUSED job par manually Resume dabao. Same marks ko resubmit mat karo. Reports mein RAW aur After QC available hain. Koi difference ho toh pehle stop karke owner ko batao.

5. Agli baar isi folder se `.\start.ps1` kaafi hai. Stop karne se pehle jobs pause karo, saved checkpoint ka wait karo, phir Ctrl+C. Port local rakho. Port forwarding mat karo. [Data wapas bhejne ka process](RETURN_TO_ORIGINAL_PC.md).
