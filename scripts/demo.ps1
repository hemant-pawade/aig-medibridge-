$ErrorActionPreference = "Stop"
$base = "http://127.0.0.1:8000"

Write-Host "1. Logging in as Receptionist..."
$loginResp = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -Body @{username="reception@aig.demo"; password="DemoPass@2026"}
$token = $loginResp.access_token
$headers = @{Authorization = "Bearer $token"}

$docs = Invoke-RestMethod -Uri "$base/doctors" -Headers $headers
$pats = Invoke-RestMethod -Uri "$base/patients?limit=5" -Headers $headers
$slot = (Get-Date).AddDays(1).ToUniversalTime().ToString("yyyy-MM-ddTHH:00:00Z")

Write-Host "2. Firing 20 concurrent booking requests..."
$jobs = 1..20 | ForEach-Object {
    Start-Job -ScriptBlock {
        param($u, $h, $pid, $did, $s)
        try {
            $body = @{patient_id=$pid; doctor_id=$did; slot_time=$s; reason="PS concurrency demo"} | ConvertTo-Json
            $r = Invoke-WebRequest -Method Post -Uri "$u/appointments" -Headers $h -ContentType "application/json" -Body $body -UseBasicParsing
            return $r.StatusCode
        } catch {
            return [int]$_.Exception.Response.StatusCode
        }
    } -ArgumentList $base, $headers, $pats[0].id, $docs[0].id, $slot
}
$codes = $jobs | Wait-Job | Receive-Job
$jobs | Remove-Job
$okCount = ($codes | Where-Object {$_ -eq 201}).Count
$conflictCount = ($codes | Where-Object {$_ -eq 409}).Count
Write-Host "Race Result -> 201 Booked: $okCount | 409 Conflict: $conflictCount"
