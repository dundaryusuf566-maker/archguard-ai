# Kurulum

English: [docs/en/Installation.md](en/Installation.md)

Size uyan yolu seçin. Hepsi aynı `archguard` komutunu ve aynı sonuçları verir.

| Yol | Kimin için | Gerekenler |
|---|---|---|
| [1. Tek adımlı kurulum](#1-tek-adımlı-kurulum) | Geliştirici bilgisayarı: Windows, macOS, Linux | Git, Python, Node.js, Go (kurulum aracı her birinin nasıl kurulacağını söyler) |
| [2. GitHub Action](#2-github-action) | GitHub'da her PR'ı denetlemek | Hiçbir şey: eylem kendini çalıştırıcıya kurar |
| [3. Docker](#3-docker) | CI sistemleri, sunucular, Docker olan her işletim sistemi | Docker |
| [4. Sürüm paketi](#4-sürüm-paketi) | Sabit, doğrulanmış bir sürümü yan yana kurmak | 1 ile aynı |

## Desteklenen platformlar

| Platform | Kurulum | Docker imajı | Doğrulayan |
|---|---|---|---|
| Windows 10/11 x64 | `install.ps1` | Docker Desktop ile | CI (windows-2025) ve proje sahibinin bilgisayarı |
| macOS 14+ (Apple silicon ve Intel) | `install.sh` | Docker Desktop ile (arm64 imajı) | CI gece çalışması ve elle tetikleme (macos-15, Apple silicon) |
| Linux x64 (Debian, Ubuntu, Fedora, RHEL ailesi, diğerleri) | `install.sh` | linux/amd64 | CI (ubuntu-24.04) |
| Linux arm64 | `install.sh` | linux/arm64 | CI imaj derlemesi (ubuntu-24.04-arm) |
| WSL 2 | WSL içinde `install.sh` | — | Linux ile aynı |

## 1. Tek adımlı kurulum

```bash
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git
cd archguard-ai
./install.sh                    # macOS, Linux, WSL
```

```powershell
git clone https://github.com/dundaryusuf566-maker/archguard-ai.git
cd archguard-ai
.\install.ps1                   # Windows; betikler engelliyse: powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Kurulum aracı şunları yapar:
1. **Gereksinimleri denetler:** Python 3.10+, Git, npm ile birlikte Node.js 20+ ve Go 1.22+. JDK 17+ isteğe bağlıdır, Java analizi için gerekir. Eksik ya da eski olan her araç için platformunuza uygun kurulum komutunu yazar ve durur: winget, Homebrew, apt veya dnf; dağıtımın paketi çok eskiyse indirme sayfası. **Sistem yazılımı kurmaz, yönetici yetkisi istemez.**
2. **Hazırlar:** Go analiz aracını derler ve npm paketlerini kilit dosyasından kurar.
3. **Ayrıştırıcıları kurar:** seçilen profilin ayrıştırıcılarını `.ci-bin/` altına tam sürüme sabitlenmiş olarak kurar.
   - `--profile core`: SARIF ve SBOM doğrulaması. Go, TypeScript, Python, Java ve sözleşme analizi için başka bir şey gerekmez.
   - `--profile full` (varsayılan): bunlara ek olarak C#, Rust, API sözleşmeleri, toplu geçiş, şifreli kasa ve bellek ölçümü.
4. **Komutu yazar:** `archguard` komutunu `.ci-bin/bin/` altına yazar ve onu PATH'e ekleyen satırı gösterir.
5. **Sonucu kanıtlar:** `archguard version`, araç denetimi ve örnek analiz çalışır. Örnek analiz bilinen sözleşme kırılmasını bulmak zorundadır.

Her adım `lab-local/install.json` dosyasına yazılır. Klasör dışına hiçbir şey yazılmaz. `git pull` sonrasında yeniden çalıştırmak güvenlidir.

| Seçenek | Etkisi |
|---|---|
| `--check` | Yalnızca gereksinimleri denetler, hiçbir şey kurmaz |
| `--profile core` / `full` | Kurulacak ayrıştırıcılar (yukarıda) |
| `--apps` | Forge ve Jira uygulamalarının paketlerini de kurar |
| `--offline` | npm'i yalnızca yerel önbellekten kurar, ayrıştırıcı kurulumunu atlar |

Sonra: `archguard demo` çalıştırın ve `lab-local/Pilot.html` dosyasını açın. Tam test paketi için `archguard test --strict` kullanın; atlanan test başarısız sayılır.

## 2. GitHub Action

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: dundaryusuf566-maker/archguard-ai@v0.14.0      # bir sürüm etiketine veya commit'e sabitleyin
  with:
    args: contracts/published.json contracts/proposed.json --consumers services --producers services --architecture architecture.json --sarif-out archguard.sarif
```

| Girdi | Varsayılan | Anlamı |
|---|---|---|
| `args` | — | `archguard <komut>` sonrasına yazacağınız argümanlar |
| `command` | `check` | `check` (dosyalar) veya `pr` (iki commit: `--base … --head …`) |
| `profile` | `core` | `full`, C#, Rust ve API sözleşmelerini ekler |
| `java` | `false` | `true`, Java kaynakları için JDK kurar |
| `language` | `en` | `en` veya `tr` |
| `fail-on-findings` | `true` | `false` ihlallerde adımı yeşil bırakır; sonucu `exit-code` çıktısından okuyun |

Eylem Linux, macOS ve Windows çalıştırıcılarında çalışır. Yalnızca `args` içinde adı geçen dosyaları yazar. PR yorumu ve kod tarama yüklemesi içeren hazır iş akışı [.github/workflows/archguard.yml](../.github/workflows/archguard.yml) dosyasındadır. Bu iki özellik siz açana kadar kapalıdır. GitLab için: [examples/gitlab-ci.yml](../examples/gitlab-ci.yml).

## 3. Docker

İmajı bugün kendiniz derleyebilirsiniz:

```bash
docker build -t archguard-ai .
docker run --rm archguard-ai version
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" archguard-ai check eski.json yeni.json --consumers src --sarif-out archguard.sarif
```

İlk etiketli sürümden itibaren [.github/workflows/release.yml](../.github/workflows/release.yml) hazır bir imaj yayımlar. İmaj linux/amd64 ve linux/arm64 içindir:

```bash
docker run --rm -v "$PWD:/work" ghcr.io/dundaryusuf566-maker/archguard-ai:<sürüm> check …
```

İmajda bütün ayrıştırıcılar kuruludur ve imaj yetkisiz bir kullanıcıyla çalışır. Windows'ta PowerShell'de `${PWD}` kullanın ve `--user` seçeneğini çıkarın.

## 4. Sürüm paketi

```bash
python tools/release.py package
python tools/release.py verify-package lab-local/release/ArchGuard-AI-<sürüm>.zip
python tools/release.py clean-check --package lab-local/release/ArchGuard-AI-<sürüm>.zip
```

Kurulan her sürüm kendi `releases/<sürüm>-<commit>/` klasöründe durur. Etkin sürümü `current.json` gösterir, bu yüzden geri dönmek yeniden kurulum gerektirmez. Etiketli sürümlerde ZIP, SHA-256 özeti ve SBOM GitHub Release'e de eklenir.

## Sorun giderme

| Belirti | Ne yapılır |
|---|---|
| Kurulum aracı eksik araç bildiriyor | Yazdığı komutu çalıştırın. PATH'in yenilenmesi için **yeni** bir konsol açın ve kurulumu yeniden çalıştırın. |
| Debian/Ubuntu'da Node.js veya Go "eski" | Dağıtım paketleri geride kalır. Yazılan adresten (nodejs.org / go.dev) kurun ya da Go'yu `.ci-bin/go` altına açın. |
| `install.ps1 cannot be loaded because running scripts is disabled` | `powershell -ExecutionPolicy Bypass -File .\install.ps1` (yalnızca bu çalıştırma için geçerlidir). |
| `python` Microsoft Store'u açıyor | Python'u `winget install Python.Python.3.13` ile kurun. Kurulum aracı `py` başlatıcısını da dener. |
| `archguard: command not found` | Kurulum aracının yazdığı satırla `.ci-bin/bin` klasörünü PATH'e ekleyin ya da `.ci-bin/bin/archguard` komutunu doğrudan çalıştırın. |
| Vekil sunucu (proxy) arkasında | Kurulumdan önce `HTTPS_PROXY` ayarlayın; pip ve npm bunu kullanır. |
| Başka bir sorun | `python tools/project.py doctor` çıktısına ve `lab-local/install.json` dosyasına bakın; ayrıntı: [Destek](Destek.md). |

## Veri

Kaynak kod yalnızca yerelde okunur; analiz ağa bağlanmaz. Kurulum aracı yalnızca PyPI ve npm kayıt deposundan sabitlenmiş paketleri indirir. Ayrıntı: [Veri işleme](Veri-Isleme.md).
