{ pkgs }: {
  deps = [
    pkgs.python311
    pkgs.python311Packages.pip

    # ffmpeg-full нужен для склейки видео и аудио (качество 1080p+)
    pkgs.ffmpeg-full

    # Сертификаты для HTTPS-запросов
    pkgs.cacert
  ];

  env = {
    PYTHONBIN = "${pkgs.python311}/bin/python3.11";
    LANG = "en_US.UTF-8";
    SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
  };
}
