!/usr/bin/env bash
# Membuat CA lokal + sertifikat server untuk Mosquitto, dan berkas untuk dibagikan ke Node.
# Pemakaian: sudo PI_IP=10.17.147.94 [PI_DNS=pi.lan] bash gen-certs.sh
# Hasil: /etc/mosquitto/certs/{ca.crt,server.crt,server.key}
#        /root/classroom-ca/ca.key   (RAHASIA, simpan offline, jangan masuk repo)
#        /root/classroom-node-kit/{ca.crt,ca_cert.h}   (dibagikan ke Node)
set -euo pipefail
: "${PI_IP:?isi PI_IP (IP statis Pi)}"
CA_DIR=/root/classroom-ca
OUT=/etc/mosquitto/certs
KIT=/root/classroom-node-kit
mkdir -p "$CA_DIR" "$OUT" "$KIT"; chmod 700 "$CA_DIR"

if [ ! -f "$CA_DIR/ca.key" ]; then
  openssl genrsa -out "$CA_DIR/ca.key" 4096
  openssl req -new -x509 -days 1825 -key "$CA_DIR/ca.key" -out "$CA_DIR/ca.crt" -subj "/CN=Classroom-CA"
  chmod 600 "$CA_DIR/ca.key"
fi

SAN="IP:${PI_IP},IP:127.0.0.1"
[ -n "${PI_DNS:-}" ] && SAN="${SAN},DNS:${PI_DNS}"
TMP="$(mktemp -d)"
openssl genrsa -out "$TMP/server.key" 2048
openssl req -new -key "$TMP/server.key" -out "$TMP/server.csr" -subj "/CN=${PI_IP}"
printf 'subjectAltName=%s\nextendedKeyUsage=serverAuth\n' "$SAN" > "$TMP/san.ext"
openssl x509 -req -in "$TMP/server.csr" -CA "$CA_DIR/ca.crt" -CAkey "$CA_DIR/ca.key" -CAcreateserial \
  -out "$TMP/server.crt" -days 825 -extfile "$TMP/san.ext"

install -m 644 "$CA_DIR/ca.crt" "$OUT/ca.crt"
install -m 644 "$TMP/server.crt" "$OUT/server.crt"
install -m 600 "$TMP/server.key" "$OUT/server.key"
chown mosquitto: "$OUT/server.key" 2>/dev/null || true
rm -rf "$TMP"

# Berkas untuk Node
install -m 644 "$CA_DIR/ca.crt" "$KIT/ca.crt"
{ echo 'const char CA_CERT[] = R"EOF('; cat "$CA_DIR/ca.crt"; echo ')EOF";'; } > "$KIT/ca_cert.h"
mkdir -p /etc/classroom && install -m 644 "$CA_DIR/ca.crt" /etc/classroom/ca.crt
echo "Sertifikat dibuat untuk ${SAN}. Server berlaku 825 hari: catat tanggal pembaruannya."
