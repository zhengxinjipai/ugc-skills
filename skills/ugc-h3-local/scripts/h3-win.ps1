#requires -Version 5.1
param(
 [ValidateSet('Configure','Doctor','Voices','V4Voices','Check','Submit','Status','Quality')]
 [string]$Action='Doctor',
 [string]$Base='http://192.168.1.23:8790/api/v1',
 [string]$Project,
 [string]$VoiceName,
 [switch]$Speech
)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Net.Http
$utf=[Text.Encoding]::UTF8
$config=Join-Path $env:LOCALAPPDATA 'ugc-h3-local/studio.xml'
function Api($route,$content=$null,$id='') {
 $method=if($content){'POST'}else{'GET'}
 $req=[Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::new($method),"$Base/$route")
 try {
  $req.Headers.Authorization=[Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',$token)
  if($id){$req.Headers.Add('Idempotency-Key',$id)}
  if($content){$req.Content=$content}
  $res=$client.SendAsync($req).GetAwaiter().GetResult()
  $txt=$res.Content.ReadAsStringAsync().GetAwaiter().GetResult()
  if(!$res.IsSuccessStatusCode){throw "HTTP $([int]$res.StatusCode) $route"}
  return ($txt|ConvertFrom-Json)
 }finally{$req.Dispose();if($res){$res.Dispose()}}
}
function ResolveVoice([string]$name) {
 $available=@((Api 'voices').voices)
 $query=$name.Trim().Normalize()
 $matches=@($available | Where-Object { $_.name.Trim().Normalize() -eq $query })
 if(!$matches.Count){
  $matches=@($available | Where-Object { $_.name.Normalize().IndexOf($query,[StringComparison]::OrdinalIgnoreCase) -ge 0 })
 }
 if($matches.Count -ne 1){throw "Expected one voice matching '$name'. Available: $($available.name -join ', ')"}
 return $matches[0]
}
if($Action -ne 'Check' -or $VoiceName){
 if($Action -eq 'Configure'){
  if($env:OS -ne 'Windows_NT'){throw 'Configure requires Windows'}
  $secret=Read-Host 'Studio API key' -AsSecureString
 }else{
  $cfg=Import-Clixml -LiteralPath $config
  $Base=$cfg.Base
  $secret=$cfg.Secret
 }
 if($Base -notmatch '^http://(10\.\d+|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+:\d+/api/v1$' -or ([uri]$Base).HostNameType -ne 'IPv4'){throw 'Invalid private IPv4 API URL'}
 $token=[Net.NetworkCredential]::new('api',$secret).Password.Trim()
 $handler=[Net.Http.HttpClientHandler]::new()
 $handler.AllowAutoRedirect=$false
 $handler.UseProxy=$false
 $client=[Net.Http.HttpClient]::new($handler)
 if($Action -in 'Configure','Doctor'){
  $info=Api 'health'
  if($info.api -ne 'v1' -or $info.queue -ne 'studio'){throw 'Unexpected health response'}
  if($Action -eq 'Configure'){
   $null=New-Item -Force -ItemType Directory (Split-Path $config)
   [pscustomobject]@{Base=$Base;Secret=$secret}|Export-Clixml -LiteralPath $config
  }
  "OK $Base";return
 }
 if($Action -eq 'V4Voices'){
  $aliases=Get-Content -LiteralPath (Join-Path $PSScriptRoot '../references/v4-aliases.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  $origin=([uri]$Base).GetLeftPart([UriPartial]::Authority)
  $catalog=$client.GetStringAsync("$origin/api/vieneu-v4/catalog").GetAwaiter().GetResult() | ConvertFrom-Json
  $q=([string]$VoiceName).Trim()
  $rows=@(foreach($v in $catalog.voices){
   $alias=[string]$aliases.($v.id)
   if(!$q -or "$alias $($v.name) $($v.id)".IndexOf($q,[StringComparison]::OrdinalIgnoreCase) -ge 0){
    [pscustomobject]@{alias=$alias;name=$v.name;v4_id=$v.id;gender=$v.gender;region=$v.region;style=$v.style;preview=if($v.preview_url){"$origin/api/vieneu-v4/samples/$($v.id)"}}
   }
  })
  $exact=@($rows|Where-Object {$_.alias -eq $q -or $_.name -eq $q -or $_.v4_id -eq $q})
  if($q -and $exact.Count){$rows=$exact}
  @{source='V4';samples=$rows}|ConvertTo-Json -Depth 5
  return
 }
 if($Action -eq 'Voices'){if($VoiceName){ResolveVoice $VoiceName|ConvertTo-Json}else{Api 'voices'|ConvertTo-Json -Depth 8};return}
}
function ReadJson($f){Get-Content -LiteralPath $f -Encoding UTF8 -Raw|ConvertFrom-Json}
$root=(Get-Location).Path
$dir=Join-Path $root '.ugc-h3'
$file=Join-Path $dir 'windows.json'
function SaveState {
 $tmp="$file.tmp"
 [IO.File]::WriteAllText($tmp,($state|ConvertTo-Json -Depth 25),$utf)
 if([IO.File]::Exists($file)){[IO.File]::Replace($tmp,$file,"$file.bak")}else{[IO.File]::Move($tmp,$file)}
}
if($Action -ne 'Check'){
 if(Test-Path -LiteralPath $file){
  $state=ReadJson $file
  if($Base -ne $state.base -or ($Project -and $Project -ne $state.title)){throw 'Project or server mismatch'}
 }elseif($Action -eq 'Submit' -and $Project){
  if(Test-Path "$dir/*.json"){throw 'Existing non-Windows project. Use a new directory.'}
  $null=New-Item -Force -ItemType Directory $dir
  $state=[pscustomobject]@{base=$Base;title=$Project;key=[guid]::NewGuid().ToString('N');shots=@()}
 }else{throw 'Missing windows.json or -Project'}
 if($Action -in 'Status','Quality'){
  foreach($r in $state.shots){
   $a=$r.receipt
   if($r.mode -eq 'ugc-intakes' -and $a.id -match '^[0-9a-f]{32}$'){$a=Api "ugc-intakes/$($a.id)"}
   $r.name;$a|ConvertTo-Json -Depth 10
   if($Action -eq 'Quality'){
    foreach($job in @($a.receipt.job_ids)+@($a.job_ids)){
     if($job -match '^[0-9a-f]{32}$'){Api "ugc-quality/$job"|ConvertTo-Json -Depth 10}
    }
   }
  };return
 }
}
$jobs=@(ReadJson 'jobs.json')
if(!$jobs.Count){throw 'Empty jobs'}
if($Speech){
 $voice=ReadJson 'speech.json';$recipe=ReadJson 'recipe.json'
 if($VoiceName){
  $role=ResolveVoice $VoiceName
  if($role.language -ne 'vi' -or !$role.native -or !$role.narration){throw 'Selected voice does not support Vietnamese native and narration'}
  $voice.speech|Add-Member -Force NoteProperty voice_id $role.voice_id
  $voice.speech|Add-Member -Force NoteProperty voice_version $role.voice_version
 }
 if($voice.speech.voice_id -eq 'YOUR_APPROVED_VOICE_ID' -or !$voice.speech.voice_id -or $voice.speech.language -ne 'vi' -or $voice.speech.mode -ne 'native' -or !$voice.speech.per_line -or $recipe.strategies.Count -ne 1 -or $recipe.strategies[0] -ne 'audio_led'){throw 'Expected approved Vietnamese 4E audio_led role'}
}elseif(Test-Path 'speech.json'){throw 'Speech plan found. Use -Speech'}
$seen=@{}
$batch=foreach($j in $jobs){
 $n=$j.id
 if($n -notmatch '^S[0-9]+$' -or $seen[$n] -or !$j.prompt -or !$j.shot_name -or $j.duration -notin (3..10) -or $j.resolution -notin 320,480,720,768,1080 -or $j.count -gt 1 -or $j.last_image -or $j.references -or $j.audio -or $j.sampling_mode -notin @($null,'turbo8')){throw "Unsupported shot $n"}
 $seen[$n]=1
 if($j.image -notmatch '^[^/\\:]+\.(png|jpe?g|webp)$'){throw 'Use a local image filename'}
 $img=Get-Item -LiteralPath (Join-Path $root $j.image)
 if($img.Length -gt 30MB -or !$img.Length -or ($img.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Invalid image'}
 $sha=(Get-FileHash -LiteralPath $img.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
 $b=[ordered]@{shot_name=$j.shot_name;duration=$j.duration;resolution=$j.resolution;prompt=$j.prompt}
 if($Speech){
  $s=$recipe.shots.$n
  $link=@($voice.shot_speech|Where-Object shot -eq $n)
  $line=@($voice.lines|Where-Object id -eq $link[0].line_ids[0])
  if(!$s -or $link.Count -ne 1 -or $link[0].line_ids.Count -ne 1 -or $line.Count -ne 1 -or !$line[0].text -or $recipe.resolution -ne $j.resolution){throw "Plan mismatch $n"}
  $b.shot_meta=[ordered]@{client_shot_id=$n;language='vi';line_ids=@($line[0].id);dialogue=$line[0].text;take_id='win-audio_led'}
  $b.voice_binding=[ordered]@{voice_id=$voice.speech.voice_id;voice_version=$voice.speech.voice_version}
  $b.prompt+="`n$($s.actions)";$b.strategy='audio_led';$b.repair=($recipe.repair -ne $false)
  $b.seed=[Convert]::ToInt32($sha.Substring(0,7),16)
  if($s.box){$b.box=$s.box}
  $route='ugc-intakes'
 }else{
  $b.mode='image';$b.count=1;$b.audio=$false;$b.ratio='9:16';$b.profile='quality';$b.sampling_mode='turbo8'
  $route='video-intakes'
 }
 $hash=[Security.Cryptography.SHA256]::Create()
 $sig=[Convert]::ToBase64String($hash.ComputeHash($utf.GetBytes($sha+($b|ConvertTo-Json -Depth 10 -Compress))))
 $hash.Dispose()
 [pscustomobject]@{name=$n;body=$b;sig=$sig;sha=$sha;img=$img;route=$route}
}
foreach($x in $batch){
 "$($x.name) $($x.route) $($x.body.duration)s $($x.body.resolution)P"
 if($Action -eq 'Check'){continue}
 $r=$state.shots|Where-Object name -eq $x.name
 if($r -and $r.sig -cne $x.sig){throw 'Changed input. Use a new project folder.'}
 if(!$r){
  $r=[pscustomobject]@{name=$x.name;sig=$x.sig;mode=$x.route;upload=[guid]::NewGuid().ToString();request=[guid]::NewGuid().ToString();asset='';receipt=$null}
  $state.shots+=@($r);SaveState
 }
 if(!$r.asset){
  $m=[Net.Http.MultipartFormDataContent]::new()
  foreach($k in @{category='object';project_key=$state.key;sha256=$x.sha;name=$x.name}.GetEnumerator()){$m.Add([Net.Http.StringContent]::new($k.Value),$k.Key)}
  $bytes=[IO.File]::ReadAllBytes($x.img.FullName)
  $digest=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($bytes)).Replace('-','')
  if($digest -ne $x.sha){throw 'Image changed during upload'}
  $m.Add([Net.Http.ByteArrayContent]::new($bytes),'file',('frame'+$x.img.Extension))
  $r.asset=(Api 'assets' $m $r.upload).id
  if($r.asset -notmatch '^[a-f0-9]{32}$'){throw 'Invalid asset ID'}
  SaveState
 }
 if(!$r.receipt){
  $b=$x.body;$b.project_key=$state.key;$b.project_name=$state.title
  if($Speech){$b.reference_ids=@($r.asset)}else{$b.first_asset_id=$r.asset}
  $payload=[Net.Http.StringContent]::new(($b|ConvertTo-Json -Depth 12 -Compress),$utf,'application/json')
  $r.receipt=Api $x.route $payload $r.request
  SaveState
 }
 $r.receipt|ConvertTo-Json -Depth 10
}
