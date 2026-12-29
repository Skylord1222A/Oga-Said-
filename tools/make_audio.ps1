# Synthesizes the 10 test voice notes with Windows SAPI text-to-speech.
#
# These are MADE-UP test clips, not real recordings: clean synthetic speech
# with no accent, noise or Pidgin. They exist only so the kill test can be
# run before real voice notes are recorded. Real notes should replace them.
#
# Usage (from the project folder):
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\make_audio.ps1

param(
    [string]$OutDir = (Join-Path $PSScriptRoot "..\tests\audio"),
    [string]$Voice = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$clips = @(
    @{ Name = "case01.wav"; Text = "We need forty extra bags of cement for the slab." },
    @{ Name = "case02.wav"; Text = "Please add twenty pieces of six inch blocks for the boundary wall." },
    @{ Name = "case03.wav"; Text = "We need three trips of sharp sand for the plastering." },
    @{ Name = "case04.wav"; Text = "Add eight lengths of P V C pipe for the bathroom." },
    @{ Name = "case05.wav"; Text = "We need fifteen boxes of floor tiles for the living room." },
    @{ Name = "case06.wav"; Text = "We need paint for the living room." },
    @{ Name = "case07.wav"; Text = "Order twenty bags of cement. That is the total we need." },
    @{ Name = "case08.wav"; Text = "The plumber says we need five more bags of cement for the soakaway." },
    @{ Name = "case09.wav"; Text = "We need thirty pieces of roofing sheets to finish the roof." },
    @{ Name = "case10.wav"; Text = "Hello, I will call you back after lunch." }
)

$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = -1
if ($Voice -ne "") {
    $synth.SelectVoice($Voice)
} else {
    $english = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like "en-*" } | Select-Object -First 1
    if ($null -eq $english) { throw "No English SAPI voice installed." }
    $synth.SelectVoice($english.VoiceInfo.Name)
}
Write-Host ("voice: " + $synth.Voice.Name)

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
foreach ($clip in $clips) {
    $path = Join-Path $OutDir $clip.Name
    $synth.SetOutputToWaveFile($path)
    $synth.Speak($clip.Text)
    $synth.SetOutputToNull()
    Write-Host ("wrote " + $path)
}

# Built-in /try sample clip. It states "extra" on purpose: without that word
# the live extractor reads the quantity as unclear and the demo shows no price.
$samplePath = Join-Path $PSScriptRoot "..\static\sample-voice.wav"
New-Item -ItemType Directory -Force -Path (Split-Path $samplePath) | Out-Null
$synth.SetOutputToWaveFile($samplePath)
$synth.Speak("Client wants fifteen extra boxes of floor tiles for the living room.")
$synth.SetOutputToNull()
Write-Host ("wrote " + $samplePath)
$synth.Dispose()
