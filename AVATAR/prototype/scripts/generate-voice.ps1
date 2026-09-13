$ErrorActionPreference = 'Stop'
$prototypeRoot = Split-Path -Parent $PSScriptRoot
# Capture the installed speech engine's actual mouth-shape events with the WAV.
# Event handlers run in C#, so they do not depend on a PowerShell event loop.
Add-Type -ReferencedAssemblies System.Speech -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Speech.Synthesis;
using System.Speech.AudioFormat;
public class SentinelViseme {
    public double start;
    public double duration;
    public int viseme;
}
public static class SentinelVoice {
    public static SentinelViseme[] Generate(string path, string text) {
        var cues = new List<SentinelViseme>();
        using (var voice = new SpeechSynthesizer()) {
            voice.SelectVoice("Microsoft Zira Desktop");
            voice.Rate = -1;
            // Use the engine's 16 kHz event clock. Requesting 22.05 kHz causes
            // this installed System.Speech build to report scaled offsets.
            voice.SetOutputToWaveFile(path, new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
            voice.VisemeReached += (sender, e) => {
                lock(cues) cues.Add(new SentinelViseme { start=e.AudioPosition.TotalSeconds, duration=e.Duration.TotalSeconds, viseme=e.Viseme });
            };
            voice.Speak(text);
            voice.SetOutputToNull();
        }
        if(cues.Count == 0) throw new Exception("Zira returned no viseme events; existing demo data must not be replaced.");
        lock(cues) return cues.ToArray();
    }
}
'@
$samples = @(
    @{ id='intro'; text="Hello. I'm Sentinel. A familiar face for your ideas, your questions, and your next step. For now, this is a small glimpse of how we could work together." },
    @{ id='capabilities'; text="Imagine talking through an idea, exploring a question, or pausing for a quick briefing. My expressions can follow the conversation. Today, you are hearing a scripted demonstration." },
    @{ id='briefing'; text="Here is a fictional briefing. Three signals are ready for review. One needs a closer look, and two can wait. Nothing here comes from live monitoring. Choose a signal, and we could explore it together." }
)
$manifest = @()
foreach ($sample in $samples) {
    $temporaryWave = Join-Path $prototypeRoot "audio\$($sample.id).pending.wav"
    $cues = [SentinelVoice]::Generate($temporaryWave, $sample.text)
    Move-Item -LiteralPath $temporaryWave -Destination (Join-Path $prototypeRoot "audio\$($sample.id).wav") -Force
    $manifest += @{id=$sample.id; text=$sample.text; audio="audio/$($sample.id).wav"; visemes=@($cues); timingSource='windows-zira-viseme-events'}
    Write-Output "$($sample.id): $($cues.Count) timed visemes"
}
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $prototypeRoot 'audio\manifest.json') -Encoding UTF8
