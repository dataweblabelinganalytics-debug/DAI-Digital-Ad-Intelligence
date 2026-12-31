# Updated data laptop par wapas laana

1. Owner laptop par handoff ke baad QC, edits, new analysis aur report generation band rakho. Ek hi writer hona chahiye. Friend ko completed state aur pending counts note karne hain. Running jobs pause karne ke baad dashboard stop karo.
2. Friend ke restored checkout mein `.\backup_database.ps1` run karo. Ye updated database, checkpoints, sealed speech, fingerprints, proposals, linked decisions aur reports ka naya encrypted snapshot banata hai. [Key instructions](DATABASE_MIGRATION.md) follow karo. Usi naye export ka .dai aur .sha256 pair owner ko do aur nayi key separately share karo.
3. Laptop par original server Ctrl+C se band karo. Matching code version use karo. Return filename ka example apne actual filename se replace karo.

```powershell
Set-Location 'P:\Media Project'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
$old = (Get-Content .\work\dai\phase1\desk-8011.profile -Raw).Trim()
$old
$pkg = Join-Path $HOME 'Downloads\RETURN-FILENAME.dai'
Get-FileHash -Algorithm SHA256 $pkg
.\restore_database.ps1 -Package $pkg
```

4. Old profile ka naam note karo. Fresh side-by-side restore incoming parent revision ko laptop ke current business data aur persistent sidecar hashes se compare karta hai. Login, playback resume aur folder discovery noise ignore hota hai. Agar laptop par bhi kaam hua hai ya parent missing hai toh CONFLICT par selector unchanged rehta hai. Dono profiles rakho. Dono se reports aur audit compare karke supervised reconciliation karo. Bina reconciliation ke selector edit ya DB copy mat karo. Automatic merge nahi hota.
5. Match hone par verified rollback backup ka path milega. Activation ke liye hi SWITCH type karo. Old DB intact rehta hai. Selector atomic replace se pehle baseline recheck hota hai. Phir `.\verify_environment.ps1` aur `.\start.ps1` chalao. Review counts, pending intervals aur reports check karo.
6. Rollback ke liye server stop karo. Agar updated profile par kuch changes kiye hain toh pehle uska verified export banao. Retained old folder ko inspect karne ke liye neeche wali command use karo. Naye terminal mein $old ko step 3 mein note kiye original profile name par set karo.

```powershell
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --profile $old --port 8011
```

Ye temporary rollback hai. Selector returned profile par hi rahega. Is mode mein backup_database.ps1 selector ko follow karega. Persistent rollback chahiye toh verified rollback package ko separate clean checkout mein restore karo, originals verify karo aur us checkout ko hi single writer rakho. Purane folders delete ya overwrite mat karo.
