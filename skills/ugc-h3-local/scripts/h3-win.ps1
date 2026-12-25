#requires -Version 5.1
param(
 [ValidateSet('Configure','Doctor','Voices','V4Voices','Preview','Check','Submit','Status','Quality')]
 [string]$Action='Doctor',
 [string]$Base='http://192.168.1.23:8790/api/v1',
 [string]$Shots,
 [ValidateSet('quick','standard')]
 [string]$Generation,
 [string]$Project,
 [string]$VoiceName,
 [switch]$Legacy4E,
 [switch]$Speech
)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Net.Http
$utf=[Text.Encoding]::UTF8
$config=Join-Path $env:LOCALAPPDATA 'ugc-h3-local/studio.xml'
function ReadJson($f){Get-Content -LiteralPath $f -Encoding UTF8 -Raw|ConvertFrom-Json}
$root=(Get-Location).Path
$dir=Join-Path $root '.ugc-h3'
$file=Join-Path $dir 'windows.json'
$choiceText='请选择生成方式：快速测试（320P，HyperFlow Flash 8bit 4 步，-Generation quick）或标准生成（768P，HyperFlow Flash 8bit 8 步，-Generation standard）'
$profiles=@{
 quick=@{resolution=320;sampling='flash4'}
 standard=@{resolution=768;sampling='flash8'}
}
$state=$null
$hasFlash=$false
if($Legacy4E -and $Generation){throw '4E 固定使用 ref_turbo8，不能选择 Flash 生成方式。'}
if($Action -in 'Preview','Check','Submit'){
 $jobs=@(ReadJson 'jobs.json')
 if($Legacy4E){Write-Output 'Legacy 4E: ref_turbo8 x1'}
 if($Legacy4E -and !$Speech){throw 'Legacy4E requires Speech'}
 if(!$jobs.Count){throw 'Empty jobs'}
 if($Shots -and $Shots -ne 'all'){
  $ids=@($Shots.Split(',') | ForEach-Object { $_.Trim() })
  if(@($ids | Select-Object -Unique).Count -ne $ids.Count -or @($ids | Where-Object { $_ -notin $jobs.id }).Count){throw 'Invalid or duplicate shot IDs'}
  $jobs=@($jobs | Where-Object { $_.id -in $ids })
 }elseif(!$Shots -and $jobs.Count -gt 1 -and $Action -eq 'Submit'){
  throw "Choose -Shots S01,S03 or -Shots all. Available: $($jobs.id -join ',')"
 }
 if($Action -eq 'Submit' -and (Test-Path -LiteralPath $file)){$state=ReadJson $file}
 foreach($j in $jobs){
  $flash=!$Legacy4E -and !$j.last_image -and ($null -eq $j.sampling_mode -or $j.sampling_mode -in 'flash4','flash6','flash8')
  if(!$flash){
   if($Generation){throw "$($j.id) 当前模式或采样不支持两档 Flash 全参考生成"}
   continue
  }
  $hasFlash=$true
  $choice=$Generation
  if($Action -eq 'Submit' -and !$choice){
   $existing=$state.shots|Where-Object name -eq $j.id
   if(!$existing){throw $choiceText}
   $choice=$existing.generation
  }
  if($choice){
   $j|Add-Member -Force NoteProperty resolution $profiles[$choice].resolution
   $j|Add-Member -Force NoteProperty sampling_mode $profiles[$choice].sampling
  }
 }
}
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
$offline=$Action -in 'Check','Preview'
if(!$offline -or $VoiceName){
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
function GetShotSignature($sha,$body) {
 $hash=[Security.Cryptography.SHA256]::Create()
 try {
  return [Convert]::ToBase64String($hash.ComputeHash($utf.GetBytes($sha+($body|ConvertTo-Json -Depth 10 -Compress))))
 } finally { $hash.Dispose() }
}
function SaveState {
 $tmp="$file.tmp"
 [IO.File]::WriteAllText($tmp,($state|ConvertTo-Json -Depth 25),$utf)
 if([IO.File]::Exists($file)){[IO.File]::Replace($tmp,$file,"$file.bak")}else{[IO.File]::Move($tmp,$file)}
}
if(!$offline){
 if(Test-Path -LiteralPath $file){
  if($Action -ne 'Submit'){$state=ReadJson $file}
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
 if($null -eq $j.resolution){$j|Add-Member NoteProperty resolution 768}
 if($null -eq $j.sampling_mode){$j|Add-Member NoteProperty sampling_mode 'flash8'}
 $reference=$j.sampling_mode -in 'flash8','flash6','flash4','native50','ref_turbo8','ref_turbo4'
 if($Speech -and !$Legacy4E -and !$reference){throw 'Native speech requires reference sampling'}
 if($n -notmatch '^S[0-9]+$' -or $seen[$n] -or !$j.prompt -or !$j.shot_name -or ($j.duration -notin (1..10) -or ($Speech -and $j.duration -lt 3)) -or $j.resolution -notin 320,480,704,720,768,1080 -or ($null -ne $j.count -and $j.count -notin (1..5)) -or $j.last_image -or $j.references -or $j.audio -or (!$reference -and $j.sampling_mode -notin 'native30','turbo8','turbo6','turbo4')){throw "Unsupported shot $n"}
 $seen[$n]=1
 if($j.image -notmatch '^[^/\\:]+\.(png|jpe?g|webp)$'){throw 'Use a local image filename'}
 if($Action -ne 'Preview'){
  $img=Get-Item -LiteralPath (Join-Path $root $j.image)
  if($img.Length -gt 30MB -or !$img.Length -or ($img.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Invalid image'}
  $sha=(Get-FileHash -LiteralPath $img.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
 }
 if($j.prompt -isnot [string] -or [string]::IsNullOrWhiteSpace($j.prompt)){throw "Missing visual prompt: $n"}
 $b=[ordered]@{shot_name=$j.shot_name;duration=$j.duration;resolution=$j.resolution;prompt=$j.prompt}
 if($Speech){
  $s=$recipe.shots.$n
  $link=@($voice.shot_speech|Where-Object shot -eq $n)
  $line=@($voice.lines|Where-Object id -eq $link[0].line_ids[0])
  if(!$s -or $link.Count -ne 1 -or $link[0].line_ids.Count -ne 1 -or $line.Count -ne 1 -or !$line[0].text -or ($Legacy4E -and $recipe.resolution -and $recipe.resolution -ne $j.resolution)){throw "Plan mismatch $n"}
  $b.shot_meta=[ordered]@{client_shot_id=$n;language='vi';line_ids=@($line[0].id);dialogue=$line[0].text;take_id='win-audio_led'}
  $b.voice_binding=[ordered]@{voice_id=$voice.speech.voice_id;voice_version=$voice.speech.voice_version}
  if($s.actions){$b.prompt+="`n$($s.actions)"}
  if($b.prompt -match '<\s*Audio\b' -or $b.prompt.Contains($line[0].text)){
   throw "Keep the audio marker and dialogue out of the visual prompt: $n"
  }
  if($Legacy4E){
   $b.strategy='audio_led'
   $b.repair=($recipe.repair -ne $false)
  }
  if($Action -ne 'Preview'){$b.seed=[Convert]::ToInt32($sha.Substring(0,7),16)}
  if($Legacy4E -and $s.box){$b.box=$s.box}
  if(!$Legacy4E){
   $visual=$b.prompt
   $face='嘴部清晰可见，口型与语音同步。'
   if($visual -match '口罩|面罩|\bmask(?:ed)?\b'){
    $face='保持参考图的面部遮挡状态，用眼神和轻微点头配合语气。'
   }
   $b.prompt='<Picture 1> 中唯一的出镜人物直接对镜说话，' + $face +
    '<Audio 1> 是本镜完整原话。人物依照这段音频的音色、发音和时序说一次，文字仅供核对，不再重读。表情自然，避免持续咧嘴笑。' +
    '仅用越南语说出本镜台词一次，不加词、不串入其他镜头的对白。保留轻微自然环境声。禁止背景音乐、旁白、其他人声和字幕。' +
    "`n" + $visual + "`n" + '台词 “' + $line[0].text + '”'
   $b.reference_audio_policy='use'
  }
 }
 if($Legacy4E){
  $route='ugc-intakes'
 }else{
  $route='video-intakes'
  $b.mode=if($reference){'reference'}else{'image'}
  $b.count=if($j.count){$j.count}else{1}
  $b.audio=[bool]$Speech
  $b.ratio='9:16'
  $b.profile='quality'
  $b.sampling_mode=$j.sampling_mode
 }
 $maxLength=if($Legacy4E){4800}else{6000}
 if($b.prompt.Length -gt $maxLength){throw "Prompt exceeds $maxLength characters: $n"}
 if($Action -eq 'Preview'){
  [pscustomobject]@{name=$n;body=$b;route=$route}
  continue
 }
 $sig=GetShotSignature $sha $b
 if($Action -eq 'Submit' -and $Speech -and !$Legacy4E){
  # Only resume the exact request saved before Chinese prompts were introduced.
  $prior=$state.shots|Where-Object name -eq $n
  if($prior -and $prior.sig -cne $sig){
   $current=$b.prompt
   $b.prompt="<Picture 1> Speak once in Vietnamese, matching <Audio 1>. " + $visual +
    "`nThe audio contains the complete line. Say it only once, with no extra speech or subtitles.`n" + $line[0].text
   $oldSig=GetShotSignature $sha $b
   if($oldSig -ceq $prior.sig){$sig=$oldSig}else{$b.prompt=$current}
  }
 }
 [pscustomobject]@{name=$n;body=$b;sig=$sig;sha=$sha;img=$img;route=$route}
}
$reviewDir=Join-Path $root 'prompt-review'
if($Action -eq 'Preview'){
 $null=New-Item -ItemType Directory -Path $reviewDir -Force
}
if($Action -in 'Preview','Submit' -and (Test-Path -LiteralPath $reviewDir)){
 if((Get-Item -LiteralPath $reviewDir).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Invalid preview directory'}
 foreach($x in $batch){
  $parts=[ordered]@{'.txt'=$x.body.prompt}
  if($Legacy4E){$parts['.dialogue.txt']=$x.body.shot_meta.dialogue}
  foreach($part in $parts.GetEnumerator()){
   $path=Join-Path $reviewDir ($x.name+$part.Key)
   if((Test-Path -LiteralPath $path) -and ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint)){throw "Invalid file: $path"}
   if($Action -eq 'Preview'){
    [IO.File]::WriteAllText($path,$part.Value,$utf)
    Write-Output $path
    Write-Output $part.Value
   }else{
    $saved=[IO.File]::ReadAllText($path,$utf).Replace("`r`n","`n")
    if(!$saved.Equals($part.Value.Replace("`r`n","`n"))){throw "Prompt differs from preview: $path"}
   }
  }
 }
}
if($Action -eq 'Preview'){
 if($hasFlash -and !$Generation){Write-Output $choiceText}
 return
}
if($Action -eq 'Submit'){
 foreach($x in $batch){
  $prior=$state.shots|Where-Object name -eq $x.name
  if($prior -and $prior.sig -cne $x.sig){throw "Changed input or generation choice: $($x.name). Use a new project folder."}
 }
}
foreach($x in $batch){
 $sampling=if($Legacy4E){'ref_turbo8 x1'}else{"$($x.body.sampling_mode) x$($x.body.count)"}
 "$($x.name) $($x.route) $($x.body.duration)s $($x.body.resolution)P $sampling"
 if($Action -eq 'Check'){continue}
 $r=$state.shots|Where-Object name -eq $x.name
 if(!$r){
  $r=[pscustomobject]@{name=$x.name;sig=$x.sig;mode=$x.route;generation=$Generation;upload=[guid]::NewGuid().ToString();request=[guid]::NewGuid().ToString();asset='';receipt=$null}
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
  if($Legacy4E -or $b.mode -eq 'reference'){$b.reference_ids=@($r.asset)}else{$b.first_asset_id=$r.asset}
  if($Speech -and !$Legacy4E){
   $lineRequest=@{project_key=$state.key;shot=$x.name;language='vi';duration=$b.duration
    voice_id=$b.voice_binding.voice_id;voice_version=$b.voice_binding.voice_version
    text=$b.shot_meta.dialogue;line_ids=$b.shot_meta.line_ids}
   $deadline=[DateTime]::UtcNow.AddSeconds(90)
   do{
    $content=[Net.Http.StringContent]::new(($lineRequest|ConvertTo-Json -Depth 6),$utf,'application/json')
    $result=Api 'dialogue' $content
    if($result.status -notin 'queued','running'){break}
    Start-Sleep -Seconds 2
   }while([DateTime]::UtcNow -lt $deadline)
   if($result.status -ne 'completed' -or $result.job_id -notmatch '^[a-f0-9]{32}$' -or $result.seconds -lt (0.7*$b.duration) -or $result.seconds -gt (0.9*$b.duration)){throw "Check speech duration: $($result.status) $($result.seconds)s"}
   $b.voice_binding.line_job_id=$result.job_id
  }
  $payload=[Net.Http.StringContent]::new(($b|ConvertTo-Json -Depth 12 -Compress),$utf,'application/json')
  $receipt=Api $x.route $payload $r.request
  if(!$Legacy4E){
   if($receipt.state -ne 'held' -or $receipt.count -ne $b.count -or
      $receipt.intake_id -notmatch '^[a-f0-9]{32}$' -or $receipt.project_id -notmatch '^[a-f0-9]{32}$' -or
      $receipt.shot_id -notmatch '^[a-f0-9]{32}$'){
    throw "批量任务回执异常，保留原请求编号续交：$($x.name)"
   }
   if($null -ne $receipt.job_ids -and (@($receipt.job_ids|Select-Object -Unique).Count -ne $b.count -or
      @($receipt.job_ids).Count -ne $b.count -or @($receipt.job_ids|Where-Object {$_ -notmatch '^[a-f0-9]{32}$'}).Count)){
    throw "批量任务编号异常，保留原请求编号续交：$($x.name)"
   }
  }
  $r.receipt=$receipt
  SaveState
 }
 $r.receipt|ConvertTo-Json -Depth 10
}
if($Action -eq 'Submit'){Write-Output '回执交接结束。请在工坊批量任务中查看进度与效果，客户端不等待生成。'}
