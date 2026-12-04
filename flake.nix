{
  description = "Eratop - Git tag explorer";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
      manifest = builtins.fromJSON (builtins.readFile ./eratop/manifest.json);
    in
    {
      packages = forAllSystems (system:
        let
          pkgs = import nixpkgs { inherit system; };
          runtimeBins =
            [ pkgs.git ]
            ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.xdg-utils ];
        in
        {
          default = pkgs.python3Packages.buildPythonApplication {
            pname = manifest.program;
            version = manifest.version;
            src = ./.;

            pyproject = true;
            build-system = with pkgs.python3Packages; [ setuptools ];

            dependencies = with pkgs.python3Packages; [
              gitpython
              tkinter
            ];

            nativeBuildInputs = pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [
              pkgs.copyDesktopItems
            ];

            env.ERATOP_SKIP_POST_INSTALL = "1";

            postPatch = ''
              sed -i 's/^post_install()//g' setup.py
            '';

            makeWrapperArgs = [
              "--suffix"
              "PATH"
              ":"
              (pkgs.lib.makeBinPath runtimeBins)
            ];

            desktopItems = pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [
              (pkgs.makeDesktopItem {
                name = manifest.program;
                exec = manifest.program;
                icon = manifest.program;
                desktopName = manifest.title;
                comment = "Explore files across git tags";
                terminal = false;
                categories = [ "Utility" "Development" ];
                startupWMClass = manifest.program;
              })
            ];

            postInstall = pkgs.lib.optionalString pkgs.stdenv.hostPlatform.isLinux ''
              install -Dm644 eratop/icon.png $out/share/pixmaps/${manifest.program}.png
            '';

            meta = with pkgs.lib; {
              description = "Desktop GUI for exploring files across git tags";
              mainProgram = manifest.program;
              platforms = platforms.unix;
            };
          };
        });

      apps = forAllSystems (system: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/${manifest.program}";
        };
      });

      devShells = forAllSystems (system:
        let
          pkgs = import nixpkgs { inherit system; };
        in
        {
          default = pkgs.mkShell {
            packages =
              with pkgs;
              [
                (python3.withPackages (ps: with ps; [
                  gitpython
                  tkinter
                ]))
                git
                ruff
                mypy
                pyright
              ]
              ++ pkgs.lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.xdg-utils ];
          };
        });
    };
}
