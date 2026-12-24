$ErrorActionPreference = 'Stop'
$root = $env:BRAINNET_GUI_HOME
if (!$root) { $root = 'D:\Modelos\GUI-V8' }
$venv = Join-Path $root 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path $python)) {
    py -3.12 -m venv $venv
    if ($LASTEXITCODE) { throw 'venv' }
}
& $python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchvision==0.23.0
if ($LASTEXITCODE) { throw 'PyTorch CPU' }
& $python -m pip install ultralytics==8.4.254 transformers==4.49.0 timm accelerate safetensors paddlepaddle==3.2.2 'paddleocr==3.8.0' numpy==1.26.4 opencv-python==4.11.0.86 onnxruntime
if ($LASTEXITCODE) { throw 'dependencies' }
& $python -m pip check
if ($LASTEXITCODE) { throw 'pip check' }
& $python -B (Join-Path $PSScriptRoot 'gui_assets.py')
if ($LASTEXITCODE) { throw 'assets' }
