{
  description = "Flake for eratop";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = {self, nixpkgs}:
    let
      supportedSystems = ["x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin"];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
    in {
      packages = forAllSystems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          # Read metadata directly from the manifest so we don't have to hardcode it
          manifest = builtins.fromJSON (builtins.readFile ./eratop/manifest.json);
        in {
          default = pkgs.python3Packages.buildPythonApplication {
            pname = manifest.program;
            version = manifest.version;
            src = ./.;

            format = "setuptools";

            propagatedBuildInputs = with pkgs.python3Packages; [
              gitpython
              tkinter  # <-- Added tkinter here
            ];

            # setup.py attempts to expand ~/.local during the Nix build evaluation.
            # We set HOME to a temporary directory to prevent the sandbox from crashing.
            preBuild = ''
              export HOME=$(mktemp -d)
            '';

            postInstall = ''
              mkdir -p $out/share/applications
              mkdir -p $out/share/pixmaps
              cp eratop/icon.png $out/share/pixmaps/${manifest.program}.png
              cat > $out/share/applications/${manifest.program}.desktop <<EOF
              [Desktop Entry]
              Version=1.0
              Name=${manifest.title}
              Exec=$out/bin/${manifest.program}
              Icon=$out/share/pixmaps/${manifest.program}.png
              Terminal=false
              Type=Application
              Categories=Utility;
              StartupWMClass=${manifest.program}
              EOF
            '';
          };
        }
      );
    };
}