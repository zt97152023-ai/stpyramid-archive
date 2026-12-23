param(
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][string]$BuildDir,
    [Parameter(Mandatory=$true)][string]$NinjaDirectory,
    [Parameter(Mandatory=$true)][string]$CmakeExe
)
# Rebuild into an empty directory, never into the frozen evidence.
$ErrorActionPreference="Stop"
if(Test-Path -LiteralPath $BuildDir){throw "Use a fresh build directory"}
$j=(Resolve-Path -LiteralPath $Source).Path
$l=$PSScriptRoot
$bd=[IO.Path]::GetFullPath($BuildDir)
$cm=(Resolve-Path -LiteralPath $CmakeExe).Path
$nin=(Resolve-Path -LiteralPath $NinjaDirectory).Path
# Requires x64 MSVC, cl, link and the Windows SDK already on PATH / INCLUDE / LIB.
& $cm -G Ninja -S $j -B $bd "-DCMAKE_MAKE_PROGRAM=$nin/ninja.exe" -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DBUILD_SHARED_LIBS=OFF -DJPEGXL_ENABLE_TOOLS=OFF -DJPEGXL_ENABLE_BENCHMARK=OFF -DJPEGXL_ENABLE_EXAMPLES=OFF -DJPEGXL_ENABLE_DOXYGEN=OFF -DJPEGXL_ENABLE_MANPAGES=OFF -DJPEGXL_ENABLE_JNI=OFF -DJPEGXL_ENABLE_SKCMS=ON -DJPEGXL_ENABLE_SJPEG=OFF -DJPEGXL_ENABLE_OPENEXR=OFF -DJPEGXL_ENABLE_TCMALLOC=OFF -DJPEGXL_ENABLE_PLUGINS=OFF "-DCMAKE_CXX_FLAGS_RELEASE=/O2 /Ob3 /arch:AVX2 /fp:precise /DHWY_COMPILE_ONLY_STATIC /DNDEBUG" "-DCMAKE_C_FLAGS_RELEASE=/O2 /arch:AVX2 /DNDEBUG" -DJPEGXL_FORCE_SYSTEM_HWY=OFF
if($LASTEXITCODE -ne 0){throw "configure"}
& $cm --build $bd --target jxl --parallel 4
if($LASTEXITCODE -ne 0){throw "compile"}
& cl.exe /nologo /std:c++17 /O2 /Ob3 /fp:precise /MD /EHsc /arch:AVX2 /DJXL_STATIC_DEFINE /LD "/I$j/lib/include" "/I$bd/lib/include" "/Fo$bd/l0.obj" "$l/l0.cpp" /link "/OUT:$bd/l0_ms.dll" "/IMPLIB:$bd/l0_ms.lib" "$bd/lib/jxl.lib" "$bd/lib/jxl_cms.lib" "$bd/third_party/highway/hwy.lib" "$bd/third_party/brotli/brotlienc.lib" "$bd/third_party/brotli/brotlidec.lib" "$bd/third_party/brotli/brotlicommon.lib"
if($LASTEXITCODE -ne 0){throw "link"}
Get-FileHash -LiteralPath "$bd/l0_ms.dll"

