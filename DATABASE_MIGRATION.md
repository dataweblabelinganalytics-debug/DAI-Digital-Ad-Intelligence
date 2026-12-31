# Working profile transfer

Studio ka active database local SQLite hai. Selector work/dai/phase1/desk-8011.profile jis folder ka naam rakhta hai usmein demo.sqlite3, speech, analysis, reports aur versioned media timing maps hain. Database file ka naam demo.sqlite3 hai, par ismein real operator work hai. PostgreSQL schema plans repository mein hain. Is workflow mein PostgreSQL ya Neon connection nahi chahiye.

## Owner export

1. Processing jobs pause karo aur final save ka wait karo. Dono machines par writers band rakho. Latest clone ya updated source checkout mein PowerShell se run karo.

```powershell
.\backup_database.ps1
```

2. Verified encrypted backup ka exact path note karo. Package har baar naye folder mein banta hai. Is initial handoff ka example yeh hai.

```powershell
$pkg = '.\work\handoff\DAI-20261231-180458-8145c7d9\DAI-20261231-180458-8145c7d9.dai'
Get-FileHash -Algorithm SHA256 $pkg
.\show_transfer_key.ps1 -Package $pkg
```

3. Key sirf original Windows account par private terminal mein dekho. Screen share, terminal recording, shell history, screenshot aur plain chat avoid karo. Owner password manager mein key secure rakhe aur sirf authorized recipient ko alag encrypted share de. .dpapi file current Windows account se tied hai. Use aur video_manifest.json ko upload mat karo. Naya export nayi key use karta hai. Key lost hone par source intact hai toh fresh export karo.

4. Sirf matching .dai aur .sha256 pair transfer karo. Recipient independently digest confirm kare. GitHub par encrypted assets private Release mein rakhna. Agar size limit exceed ho toh exact pair encrypted removable drive par de sakte ho. Plain DB, raw evidence, .env aur videos Git se bahar rakho.

## Restore

[Setup](SECOND_PC_SETUP.md) follow karo. Sender machine ke bahar key hidden prompt mein enter hoti hai. Optional isolated restore ke liye `.\restore_database.ps1 -Package $pkg -StageOnly` use karo. Ye ek separate folder verify karta hai aur selector unchanged rakhta hai. Normal restore bhi hamesha naya folder banata hai. Existing selector hone par return rules apply hote hain. Failure par partial folder ko manually activate mat karo.

## Integrity aur privacy

SQLite online backup committed WAL data include karta hai. In-memory copy se login rows clear aur vacuum hote hain. Original unchanged rehta hai. Integrity, foreign keys, work states, packet seals, report digests aur sidecar inventory do baar check hote hain. Active processing, pending indexing ya changing data se export fail ho sakta hai. Writers stop karke retry karo.

Package mein DB, maps, source timestamps, sealed ASR, analysis JSON/checkpoints/derived arrays aur ready reports hain. AES-256-GCM random per-export key aur nonce use karta hai. Outer SHA-256, authentication tag, member hashes aur restored business revision verify hote hain. Restore ke baad extracted profile local plain working files hai. Private Windows account aur disk encryption use karo. Raw media, previews, model weights aur temporary decoded images/audio alag hain. Later work derived temporary media regenerate kar sakta hai. Existing compatible transcription cache reuse hoti hai.

Existing transferred linked originals aur verified direct H.264/AAC source supported hain. Kisi future managed recording ko proxy chahiye ho toh transfer refuse ho sakta hai. Original ko intact rakho. Backup ready hone ka proof successful verification hai.
