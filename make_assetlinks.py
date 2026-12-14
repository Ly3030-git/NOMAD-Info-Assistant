"""从 APK 读取签名指纹，生成 TWA 全屏所需的 assetlinks.json。
用法: python make_assetlinks.py <APK路径> [包名]
包名不填时尝试从已知值推断，默认 com.nomad.app。
"""
import sys, subprocess, re, json, os

BASE = os.path.dirname(os.path.abspath(__file__))


def apk_fingerprint(apk):
    """用 keytool 读 APK 签名证书的 SHA-256 指纹。"""
    out = subprocess.run(
        ["keytool", "-printcert", "-jarfile", apk],
        capture_output=True, text=True, errors="replace",
    )
    text = out.stdout + out.stderr
    m = re.search(r"SHA256:\s*([0-9A-Fa-f:]{40,})", text)
    if not m:
        raise RuntimeError("读不到签名指纹。原始输出：\n" + text[:500])
    return m.group(1).strip().upper()


def main():
    if len(sys.argv) < 2:
        print("用法: python make_assetlinks.py <APK路径> [包名]")
        sys.exit(1)
    apk = sys.argv[1]
    pkg = sys.argv[2] if len(sys.argv) > 2 else "com.nomad.app"
    if not os.path.exists(apk):
        print("找不到 APK:", apk)
        sys.exit(1)

    fp = apk_fingerprint(apk)
    print("签名指纹:", fp)
    print("包名:", pkg)

    data = [{
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": pkg,
            "sha256_cert_fingerprints": [fp],
        },
    }]
    dest = os.path.join(BASE, "assetlinks.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("已生成:", dest)
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
