# Demo encadenada para la predefensa (Windows/PowerShell).
# No depende de internet: usa piggymetrics como carpeta local en prototipo/datos/.
# Levanta la API aparte (uvicorn), este script solo hace llamadas HTTP.

$ErrorActionPreference = "Stop"
$API = "http://127.0.0.1:8000"

function PostJson($ruta, $cuerpo) {
    return Invoke-RestMethod -Uri "$API$ruta" -Method Post -ContentType "application/json" `
        -Body ($cuerpo | ConvertTo-Json -Compress)
}

function GetJson($ruta) { return Invoke-RestMethod -Uri "$API$ruta" }

Write-Host "`n== 1. Verificando que la API responde ==" -ForegroundColor Cyan
try { $null = GetJson "/salud" } catch { throw "No hay API en $API. Levantala con 'uvicorn app.main:app --port 8000'." }

Write-Host "== 2. Registrando piggymetrics como carpeta local ==" -ForegroundColor Cyan
$repo = PostJson "/repositorios" @{nombre = "piggymetrics-demo"; origen = "local"; url = "piggymetrics"}
Write-Host ("   repo id = {0}" -f $repo.id)

Write-Host "== 3. Lanzando analisis ==" -ForegroundColor Cyan
$analisis = PostJson "/analisis" @{repositorio_id = $repo.id}
$id = $analisis.id
Write-Host ("   analisis id = {0}" -f $id)

for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    $estado = GetJson "/analisis/$id"
    if ($estado.estado -in @("Completado", "Fallido")) { break }
}
if ($estado.estado -ne "Completado") { throw ("Analisis {0}: {1}" -f $estado.estado, $estado.motivo_error) }
Write-Host ("   Completado en {0} s" -f $estado.duracion_s) -ForegroundColor Green

Write-Host "== 4. Grafo guardado ==" -ForegroundColor Cyan
$grafo = GetJson "/analisis/$id/grafo"
$nodos = @($grafo.elementos | Where-Object { -not $_.data.source })
$aristas = @($grafo.elementos | Where-Object { $_.data.source })
Write-Host ("   {0} elementos, {1} relaciones" -f $nodos.Count, $aristas.Count)

Write-Host "`n== 5. Evaluacion contra las dos referencias ==" -ForegroundColor Cyan
foreach ($nombre in @("piggymetrics", "piggymetrics_microsecend")) {
    $ref = GetJson "/referencias/$nombre"
    $m = PostJson "/analisis/$id/evaluacion" $ref
    Write-Host ("`n   Referencia: {0}" -f $nombre) -ForegroundColor Yellow
    Write-Host ("   {0,-16} {1,4} {2,4} {3,4}  {4,-6}{5,-6}{6}" -f "caracteristica", "VP", "FP", "FN", "P", "R", "F1")
    foreach ($fila in $m) {
        Write-Host ("   {0,-16} {1,4} {2,4} {3,4}  {4,-6:F2}{5,-6:F2}{6:F2}" -f `
            $fila.caracteristica, $fila.vp, $fila.fp, $fila.fn, $fila.precision, $fila.exhaustividad, $fila.f1)
    }
}

Write-Host ("`nAbri la interfaz en {0}/ (usa el id {1})." -f $API, $id) -ForegroundColor Green
