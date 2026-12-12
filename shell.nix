{ pkgs ? import <nixpkgs> { config.allowUnfree = true; } }:

let
  # O kokoro exige Python >= 3.10 e < 3.13
  python = pkgs.python312;
in
pkgs.mkShell {
  packages = [
    python
    pkgs.espeak-ng   # fonemização (necessária para português)
    pkgs.ffmpeg      # fallback para gravar MP3
    pkgs.libsndfile  # usada pelo soundfile
  ];

  shellHook = ''
    # Bibliotecas nativas que as wheels do pip (torch, soundfile) esperam encontrar
    export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath [
      pkgs.stdenv.cc.cc.lib
      pkgs.zlib
      pkgs.libsndfile
    ]}:$LD_LIBRARY_PATH"

    # Ambiente virtual local, criado só na primeira vez
    if [ ! -d .venv ]; then
      echo ">> Criando .venv e instalando dependências (só na primeira vez)..."
      python -m venv .venv
      .venv/bin/pip install --upgrade pip
      .venv/bin/pip install kokoro soundfile numpy
    fi
    source .venv/bin/activate
  '';
}
