![Sade — Windows dijital ayak izi temizleyicisi](assets/sade-banner.webp)

# Sade

[English](README.md) · **Türkçe**

**Windows için önizlemeli dijital ayak izi temizleyicisi.** Sade, mevcut Windows
kullanıcısının yeniden oluşturulabilen tarayıcı önbelleğini ve eski geçici
dosyalarını inceler. Ağ bağlantısı ve yönetici yetkisi gerektirmez.

Sade, OSINT ve çevrimiçi görünürlüğü inceleyen [Mesa](https://github.com/dRafaleD/Mesa)
projesinden ayrı geliştirilir.

## Terminal ana menüsü

```powershell
py -3 .\sade.py --lang tr
```

Ana menü sistem bilgilerini ve tarayıcı önbellekleri ile geçici dosyalar için
önizleme kısayollarını gösterir. Önizleme için 1-5, analiz için 6, yardım için
? ve çıkış için 0 tuşunu kullanın. Düz metin için `--no-color` seçeneğini veya `NO_COLOR`
ortam değişkenini kullanabilirsiniz.

## Windows masaüstü uygulaması

```powershell
py -3 .\sade.py --gui --lang tr
```

Masaüstü uygulaması Tkinter içeren bir Python kurulumu gerektirir. Tarayıcıları,
geçici dosya yaşını ve minimum boyutu seçip **Analizi başlat** düğmesine basın.
Sekmelerde kategori toplamları, dosya yaşları ve en büyük 250 uygun dosyaya
kadar önizleme bulunur. Dosya yolları `AppData/Local` klasörüne göredir.

Toplu sonuçları kaydetmek için **Analizi JSON olarak kaydet** düğmesini kullanın.
Değişimi görmek için aynı filtrelerle analiz çalıştırın ve **Önceki analizle
karşılaştır** düğmesiyle eski JSON raporunu açın. Masaüstü arayüzü önizleme yapar.
Temizliği uygulamak için terminalde hedef ve `--apply` kullanın.

## Paylaşmadan önce fotoğraf gizliliği

JPEG veya PNG fotoğraftaki gömülü bilgileri inceleyip ayrı bir temiz kopya
oluşturun. İnceleme EXIF ve GPS gibi bilgi türlerini gösterir, değerlerini
yazdırmaz.

```powershell
py -3 -m pip install Pillow
py -3 .\sade.py --lang tr photo inspect .\fotograf.jpg
py -3 .\sade.py --lang tr photo clean .\fotograf.jpg --output .\fotograf-temiz.jpg
```

Masaüstünde **Fotoğraf gizliliği** düğmesiyle görseli seçip bilgi türlerini
inceleyebilir ve kopyanın kaydedileceği konumu belirleyebilirsiniz. Sade,
fotoğraf yönünü ve PNG şeffaflığını korur. Çıktı aynı biçimde yeni bir dosya
olmalıdır. JPEG yeniden sıkıştırılır. Gömülü renk profili kaldırıldığında
renkler farklı görünebilir. Pillow yalnızca fotoğraf araçları için gerekir.

## Bağlantı temizleme ve dosya doğrulama

```powershell
py -3 .\sade.py --lang tr link 'https://example.org/?id=42&utm_source=newsletter'
Get-Content .\links.txt | py -3 .\sade.py --lang tr link --stdin
py -3 .\sade.py --lang tr hash .\belge.pdf
```

Bağlantı temizleme `utm_source` ve `fbclid` gibi tanınan takip parametrelerini
kaldırır. Diğer sorgu parametreleri ile bağlantıdaki bölüm işaretini korur.
Tanınan imza parametresi varsa bağlantıyı olduğu gibi bırakır. Toplu mod satır
başına bir bağlantı okur. Temiz bağlantılar standart çıktıya, uyarılar standart
hata akışına yazılır.

Dosyayı doğrulamak için `--expect SHA256` ile güvenilen bir kaynaktan aldığınız
64 karakterlik özeti verin. Eşleşme yoksa çıkış kodu `1` olur. İki araç da
çevrimdışı çalışır. Masaüstündeki **Paylaşım araçları** bölümünden temiz
bağlantıyı veya hesaplanan dosya özetini kopyalayabilirsiniz.

## Temizleme kapsamı

| Hedef | Kapsam |
| --- | --- |
| `browser` | Chrome, Edge ve Brave'in varsayılan konumlarındaki `Default` ve `Profile N` profillerine ait `Cache/Cache_Data` dosyaları |
| `temp` | Kullanıcının `AppData/Local/Temp` dizininde, en az 7 gündür değişmemiş ve doğrudan dizinin içinde bulunan `.tmp` dosyaları |
| `all` | Her iki hedef |

Tarayıcı ziyaret geçmişi, çerezler, parolalar, yer işaretleri ve oturum
verileri bu kapsamın dışındadır. Özel tarayıcı veri konumları taranmaz.
Çevrimiçi bir profili veya web sitesinde yayımlanmış bir kaydı kaldırmak
için ilgili hizmetin kendi gizlilik ve hesap ayarlarını kullanın.

## Kullanım

Windows ve Python 3.10 veya üzeri gerekir. Komutları proje klasöründen çalıştırın. Üçüncü taraf Python paketi gerekmez.

```powershell
py -3 .\sade.py --lang tr browser
py -3 .\sade.py --lang tr temp
py -3 .\sade.py --lang tr all
```

İngilizce varsayılandır. `--lang tr` veya `SADE_LANG=tr` ile Türkçeyi seçebilirsiniz.

Bu komutlar yalnızca dosya listesini ve toplam boyutu gösterir. Önizlemeyi
inceledikten sonra ilgili tarayıcıları kapatın ve onaylı temizleme için
`--apply` kullanın.

```powershell
py -3 .\sade.py --lang tr browser --apply
```

Sade dosya listesini yeniden gösterir ve silmeden önce terminalde onay ister.
Önizlemeden sonra değişen dosyaları, bağlantıları ve erişemediği konumları
atlar. Önbellek tarayıcı tarafından tekrar oluşturulabilir.

## Tarayıcı ve geçici dosya yaşı seçimi

```powershell
py -3 .\sade.py --lang tr browser --browser firefox
py -3 .\sade.py --lang tr browser --browser chrome --browser edge --summary
py -3 .\sade.py --lang tr all --browser firefox --min-age-days 30 --summary --json
```

Varsayılan seçim Chrome, Edge ve Brave'dir. Bir veya daha fazla tarayıcıyı
seçmek için `--browser` kullanın. Firefox yalnızca açıkça seçildiğinde taranır.
Sade, Firefox için `AppData/Local/Mozilla/Firefox/Profiles` altındaki standart
yerel profillerde `cache2/entries` klasörünün doğrudan içindeki tanınan disk
önbelleği dosyalarına bakar. Temizliği uygulamadan önce Firefox'u kapatın.

`temp` veya `all` ile `--min-age-days` kullanarak geçici dosyalar için yedi
günlük alt sınırı yükseltin. `all` seçildiğinde tarayıcı filtresi önbelleğe, yaş
filtresi ise geçici dosyalara uygulanır. JSON çıktısında etkin seçimler
`filters` alanında görünür.

## Önizleme biçimleri

```powershell
py -3 .\sade.py --lang tr all --summary
py -3 .\sade.py --lang tr browser --json
py -3 .\sade.py --lang tr all --summary --json
```

Varsayılan önizleme uygun dosyaları listeler, tarayıcı başına ve geçici dosyalar
için toplamları gösterir. `--summary` tek tek dosya yollarını gizler. `--json`,
sayıları ve bayt cinsinden boyutları içeren sürümlü bir raporu standart çıktıya
yazar. Tam JSON raporundaki yollar, kullanıcının `AppData/Local` klasörüne
göredir. Dosya adları olmadan özet almak için iki seçeneği birlikte kullanın.

Her iki seçenek de önizleme içindir. Listeyi inceleyip `--apply` ile silmeyi
onaylamak için bu seçenekleri kaldırın.

| Çıkış kodu | Anlamı |
| --- | --- |
| `0` | İşlem tamamlandı, uygun dosya bulunamadı veya onay verilmedi |
| `1` | Bir veya daha fazla konuma erişilemedi ya da dosya işlenemedi |
| `2` | Geçersiz seçenek, desteklenmeyen sistem veya temizleme onayı alınamadı |

## Yerel dijital ayak izi analizi

Desteklenen tarayıcı önbellekleri ile temizliğe uygun geçici dosyaları toplu
olarak incelemek için ana menüde 6'yı seçin veya şu komutları kullanın:

```powershell
py -3 .\sade.py --lang tr audit
py -3 .\sade.py --lang tr audit --browser firefox --min-age-days 30 --json
```

Terminal kategorileri boyuta göre sıralar ve son değiştirilme zamanına göre
yaş dağılımını gösterir. JSON biçiminde genel dağılım `age_by_last_modified`,
kategoriye göre dağılım ise `age_by_group` alanındadır. Analiz dosya adlarını,
içeriklerini ve ziyaret edilen adresleri göstermez. Tek tek dosyaları
önizlemek için `all`, `browser` veya `temp` komutunu kullanın.

### İki yerel analizi karşılaştırma

```powershell
py -3 .\sade.py --lang tr audit --json > sade-before.json
py -3 .\sade.py --lang tr audit --baseline .\sade-before.json
```

Örneğin aynı Windows profilinde ilk komutu temizlemeden önce, ikinci komutu
temizlemeden sonra çalıştırın. İki çalıştırmada da aynı tarayıcı, yaş ve boyut
filtrelerini kullanın. Negatif değerler uygun dosya sayısının veya boyutun
azaldığını gösterir. Bir konuma erişilemezse Sade karşılaştırma sonucu üretmez.

İkinci komuta `--json` eklerseniz farkları `comparison` alanında alırsınız.
Analiz raporu, en büyük kategoriyi ve toplam uygun boyuttaki yuvarlanmış
yüzdesini `largest_group` alanında da gösterir.

## En büyük uygun dosyaları bulma

```powershell
py -3 .\sade.py --lang tr all --min-size-kib 1024 --largest-first
```

`--min-size-kib 1024` yalnızca 1 MiB ve üstü dosyaları dahil eder.
`--largest-first` metin ve JSON önizlemelerinde dosyaları boyuta göre azalan
sıralar. Temizliği aynı adaylarla sınırlamak için `--apply` ile birlikte aynı
boyut filtresini kullanın. Bu seçenekler kullanıldığında JSON çıktısında
alt sınır `filters.min_size_kib` alanında, sıralama ise `sort` alanında
`size_desc` olarak görünür.

## Test

```powershell
py -3 -m unittest -v
```

Testler geçici bir klasörde oluşturulan örnek dosyaları kullanır.

## Lisans

MIT. [Lisans metni](LICENSE).
