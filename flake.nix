{
  description = "Python development setup with Nix";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs?ref=nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
    rust-overlay = {
      url = "github:oxalica/rust-overlay";
      inputs = {
        nixpkgs.follows = "nixpkgs";
      };
    };
  };

  outputs = { nixpkgs, flake-utils, rust-overlay, ... }:
  flake-utils.lib.eachDefaultSystem (
    system:
    let
      overlays = [ (import rust-overlay) ];
      pkgs = import nixpkgs { inherit system overlays; };
    in
    {
      devShells.default = pkgs.mkShell {
        packages = with pkgs; [
          python314
          python314Packages.curl-cffi
          python314Packages.numpy
          python314Packages.pymupdf
          python314Packages.pytesseract
          python314Packages.pytest
          python314Packages.python-dotenv
          python314Packages.scikit-image
          tesseract
        ];
      };
      devShells.mini = pkgs.mkShell {
        packages = with pkgs; [
          python314
          python314Packages.curl-cffi
          python314Packages.python-dotenv
        ];
      };
      devShells.mensa-api = pkgs.mkShell {
        buildInputs = with pkgs; [
          rust-bin.stable.latest.default
        ];
        shellHook = ''
          cd fetch_mensa
          cargo build
        '';
      };
    }
  );
}

