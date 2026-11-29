"""1.21.0 «عواصم»: countries and their capitals. Each line: country|other names = capital|other names.
The first name on each side is the one shown in chat; every name on the other side wins (Arabic spellings and the English
name). ال, أ/إ/آ, ة/ه, tashkeel and spaces don't matter (minigames.trivia_key).

Countries whose capital has the same name (الكويت، الجزائر، تونس، جيبوتي، سنغافورة...) are left out: the answer would be
in the question. Places whose capital is argued about are left out too.
EASY: Arab countries and the world's best-known; MEDIUM: well known; HARD: for people who know a lot, including the
tricky ones where the capital isn't the famous city (those are fun: chat argues)."""

_EASY = """
السعودية|المملكة العربية السعودية|المملكة|Saudi Arabia|KSA=الرياض|Riyadh
الإمارات|الامارات العربية المتحدة|UAE|Emirates=أبوظبي|أبو ظبي|Abu Dhabi
قطر|Qatar=الدوحة|Doha
البحرين|Bahrain=المنامة|Manama
عمان|سلطنة عمان|Oman=مسقط|Muscat
اليمن|Yemen=صنعاء|Sanaa|Sana'a
العراق|Iraq=بغداد|Baghdad
سوريا|سورية|Syria=دمشق|الشام|Damascus
الأردن|Jordan=عمّان|Amman
لبنان|Lebanon=بيروت|Beirut
مصر|Egypt=القاهرة|Cairo
السودان|Sudan=الخرطوم|Khartoum
ليبيا|Libya=طرابلس|طرابلس الغرب|Tripoli
المغرب|Morocco=الرباط|Rabat
فرنسا|France=باريس|Paris
بريطانيا|المملكة المتحدة|إنجلترا|انقلترا|UK|England|Britain=لندن|London
إيطاليا|Italy=روما|Rome
إسبانيا|اسبانيا|Spain=مدريد|Madrid
ألمانيا|Germany=برلين|Berlin
اليابان|Japan=طوكيو|Tokyo
الصين|China=بكين|Beijing
روسيا|Russia=موسكو|Moscow
أمريكا|الولايات المتحدة|أميركا|امريكا|USA|America|United States=واشنطن|واشنطن دي سي|Washington|Washington DC
تركيا|Turkey|Türkiye=أنقرة|انقرة|Ankara
كوريا الجنوبية|كوريا|South Korea|Korea=سيول|سول|Seoul
الهند|India=نيودلهي|نيو دلهي|دلهي|New Delhi|Delhi
اليونان|Greece=أثينا|Athens
كندا|Canada=أوتاوا|اوتاوا|Ottawa
"""

_MEDIUM = """
موريتانيا|Mauritania=نواكشوط|Nouakchott
الصومال|Somalia=مقديشو|Mogadishu
أستراليا|استراليا|Australia=كانبرا|Canberra
البرازيل|Brazil=برازيليا|Brasilia
الأرجنتين|Argentina=بوينس آيرس|بوينس ايرس|بيونس آيرس|Buenos Aires
المكسيك|Mexico=مكسيكو سيتي|مكسيكو|مدينة مكسيكو|Mexico City
البرتغال|Portugal=لشبونة|Lisbon
هولندا|Netherlands|Holland=أمستردام|امستردام|Amsterdam
بلجيكا|Belgium=بروكسل|Brussels
النمسا|Austria=فيينا|Vienna
السويد|Sweden=ستوكهولم|Stockholm
النرويج|Norway=أوسلو|اوسلو|Oslo
الدنمارك|Denmark=كوبنهاغن|كوبنهاجن|Copenhagen
فنلندا|Finland=هلسنكي|Helsinki
بولندا|Poland=وارسو|Warsaw
أيرلندا|ايرلندا|Ireland=دبلن|Dublin
إيران|Iran=طهران|Tehran
باكستان|Pakistan=إسلام آباد|اسلام اباد|Islamabad
أفغانستان|Afghanistan=كابل|Kabul
إندونيسيا|اندونيسيا|Indonesia=جاكرتا|Jakarta
ماليزيا|Malaysia=كوالالمبور|كوالا لمبور|Kuala Lumpur
تايلاند|Thailand=بانكوك|Bangkok
الفلبين|Philippines=مانيلا|Manila
فيتنام|Vietnam=هانوي|Hanoi
كوريا الشمالية|North Korea=بيونغ يانغ|بيونغيانغ|بيونج يانج|Pyongyang
كينيا|Kenya=نيروبي|Nairobi
إثيوبيا|اثيوبيا|الحبشة|Ethiopia=أديس أبابا|اديس ابابا|Addis Ababa
تشيلي|Chile=سانتياغو|سانتياجو|Santiago
كولومبيا|Colombia=بوغوتا|بوجوتا|Bogota
بيرو|Peru=ليما|Lima
أوكرانيا|اوكرانيا|Ukraine=كييف|كيف|Kyiv|Kiev
كوبا|Cuba=هافانا|Havana
سويسرا|Switzerland=برن|بيرن|Bern
نيجيريا|Nigeria=أبوجا|ابوجا|Abuja
المجر|هنغاريا|Hungary=بودابست|Budapest
التشيك|Czechia|Czech Republic=براغ|Prague
"""

_HARD = """
نيوزيلندا|New Zealand=ويلينغتون|ولينغتون|ويلنجتون|Wellington
كازاخستان|Kazakhstan=أستانا|استانا|أستانه|نور سلطان|Astana
أوزبكستان|اوزبكستان|Uzbekistan=طشقند|Tashkent
تركمانستان|Turkmenistan=عشق آباد|عشق اباد|Ashgabat
أذربيجان|اذربيجان|Azerbaijan=باكو|Baku
أرمينيا|ارمينيا|Armenia=يريفان|Yerevan
جورجيا|Georgia=تبليسي|Tbilisi
منغوليا|Mongolia=أولان باتور|اولان باتور|أولانباتار|Ulaanbaatar
نيبال|Nepal=كاتماندو|Kathmandu
بنغلاديش|بنجلاديش|Bangladesh=دكا|داكا|Dhaka
ميانمار|بورما|Myanmar|Burma=نايبيداو|نايبيتاو|Naypyidaw
كمبوديا|Cambodia=بنوم بنه|بنوم بن|Phnom Penh
لاوس|Laos=فيينتيان|فينتيان|Vientiane
رومانيا|Romania=بوخارست|Bucharest
بلغاريا|Bulgaria=صوفيا|Sofia
صربيا|Serbia=بلغراد|Belgrade
كرواتيا|Croatia=زغرب|زاغرب|Zagreb
سلوفاكيا|Slovakia=براتيسلافا|Bratislava
سلوفينيا|Slovenia=ليوبليانا|Ljubljana
ألبانيا|البانيا|Albania=تيرانا|Tirana
آيسلندا|ايسلندا|Iceland=ريكيافيك|ريكيافيك|ريكجافيك|Reykjavik
ليتوانيا|Lithuania=فيلنيوس|Vilnius
لاتفيا|Latvia=ريغا|ريجا|Riga
إستونيا|استونيا|Estonia=تالين|Tallinn
بيلاروسيا|روسيا البيضاء|Belarus=مينسك|Minsk
مالطا|Malta=فاليتا|Valletta
قبرص|Cyprus=نيقوسيا|Nicosia
السنغال|Senegal=داكار|Dakar
غانا|Ghana=أكرا|اكرا|Accra
مالي|Mali=باماكو|Bamako
النيجر|Niger=نيامي|Niamey
تشاد|Chad=نجامينا|انجامينا|N'Djamena
أوغندا|اوغندا|Uganda=كمبالا|Kampala
رواندا|Rwanda=كيغالي|كيجالي|Kigali
أنغولا|انغولا|Angola=لواندا|Luanda
زيمبابوي|Zimbabwe=هراري|Harare
مدغشقر|Madagascar=أنتاناناريفو|انتاناناريفو|Antananarivo
الكاميرون|Cameroon=ياوندي|Yaounde
جزر القمر|القمر|Comoros=موروني|Moroni
إريتريا|اريتريا|Eritrea=أسمرة|اسمرة|اسمرا|Asmara
تنزانيا|Tanzania=دودوما|Dodoma
ساحل العاج|كوت ديفوار|Ivory Coast=ياموسوكرو|Yamoussoukro
الإكوادور|الاكوادور|Ecuador=كيتو|Quito
فنزويلا|Venezuela=كاراكاس|Caracas
الأوروغواي|الاوروغواي|أوروغواي|Uruguay=مونتيفيديو|Montevideo
باراغواي|باراجواي|Paraguay=أسونسيون|اسونسيون|Asuncion
جامايكا|Jamaica=كينغستون|كينجستون|Kingston
بروناي|Brunei=بندر سري بكاوان|Bandar Seri Begawan
"""


def _parse(raw):
    out = []
    for line in raw.strip().splitlines():
        if "=" not in line:
            continue
        left, right = line.split("=", 1)
        out.append(([x.strip() for x in left.split("|") if x.strip()], [x.strip() for x in right.split("|") if x.strip()]))
    return out


LEVELS = {"easy": _parse(_EASY), "medium": _parse(_MEDIUM), "hard": _parse(_HARD)}
