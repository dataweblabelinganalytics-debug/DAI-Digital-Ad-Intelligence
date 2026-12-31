# Hardware aur Whisper Large V3

PowerShell mein project root se, server band hone par checks chalao.

```powershell
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors
Get-CimInstance Win32_OperatingSystem | Select-Object TotalVisibleMemorySize,FreePhysicalMemory
Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion
.\verify_environment.ps1
```

Memory CIM values KiB mein hain. Verification nvidia-smi PATH ya standard NVSMI install se VRAM, driver aur CUDA capability dikhata hai jab tool available ho. CTranslate2 ka CUDA device count aur supported compute types alag se check hote hain. Zero ya driver error aane par CPU path available reh sakta hai.

- Studio offline path speech_cache.config / bounded_asr se Large V3 CPU INT8 use karta hai. Beam 1, VAD aur word timestamps preserved hain. Generic CLI ki WHISPER_DEVICE setting Studio ko GPU pe switch nahi karti. Guard thresholds aur worker policy unchanged hain.
- Setup model ko config/large_v3_manifest.json ke pinned revision se download kar sakta hai. Existing mismatched bytes preserve hote hain aur setup rukta hai. Weights ko Git mein mat daalo. ffmpeg aur ffprobe PATH par chahiye. Windows OCR installed user language packs use karta hai. Relevant OCR languages Windows Settings mein check karo.
- GPU next step sirf proposal hai. NVIDIA driver aur installed CTranslate2 ke compatible CUDA libraries aur cuDNN check karo. Supported compute types aur available VRAM verify karo. Alag approval ke baad isolated worker mein device selection, cache compatibility, memory guards, CPU fallback aur same selected samples ki quality test karo. Abhi GPU mode enable nahi hua hai.
