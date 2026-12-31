# Original videos kaise jodein

Owner ke export folder mein video_manifest.json aur restore ke baad selected profile mein handoff.json ki videos list hai. Ismein filename, relative path, bytes, SHA-256, duration, dimensions, fps, platform, channel, source_id, recording ID aur media version hain. Ye files Git mein mat daalo.

```powershell
$name = (Get-Content .\work\dai\phase1\desk-8011.profile -Raw).Trim()
$m = Get-Content ".\work\dai\phase1\$name\handoff.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$m.videos | Format-Table path, duration, resolution, fps, at_export
$m.videos | Select-Object path,id,sha256,bytes
```

- Dashboard band rakho. Verified wale paanch originals ko alag offline transfer se input_videos mein unke exact relative path aur filename ke saath copy karo. Local regular files use karo. Rename, re-encode, shortcuts, hard links aur symlinks avoid karo.
- Purani Missing entry ki history rakhi gayi hai. Is file ko dhoondhna ya dobara banaana zaroori nahi hai.
- `.\verify_environment.ps1` size aur SHA-256 check karke local locators banata hai. Wrong original ya missing required file par ruk jao. Correct file milne ke baad verification repeat karo. Purani registration delete mat karo.
- Studio ke Import health mein Missing ya Failed aaye toh processing start mat karo. Hash mismatch par original ID reuse nahi hoti. Duplicate bytes ko naye path par daalne se job resume nahi hota. Is handoff ke dauraan unrelated videos add mat karo.
- Local copy ya path change ke baad dobara verify karo. Direct H.264/AAC source ka presentation offset restore mein preserve hota hai.
