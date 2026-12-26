"""Ports, airports and countries that turn up in freight mail, for reading lanes without a model."""

from typing import Optional

COUNTRIES: dict[str, str] = {
    alias: name
    for name, aliases in {
        "China": "china prc p.r.c. p.r.china",
        "Saudi Arabia": "saudi_arabia ksa k.s.a. saudi kingdom_of_saudi_arabia",
        "United Arab Emirates": "united_arab_emirates uae u.a.e. emirates",
        "United States": "united_states usa u.s.a. us u.s. united_states_of_america america",
        "United Kingdom": "united_kingdom uk u.k. great_britain england scotland wales",
        "India": "india",
        "Pakistan": "pakistan",
        "Bangladesh": "bangladesh",
        "Sri Lanka": "sri_lanka",
        "Turkey": "turkey türkiye turkiye",
        "Germany": "germany deutschland",
        "France": "france",
        "Italy": "italy italia",
        "Spain": "spain españa",
        "Portugal": "portugal",
        "Netherlands": "netherlands the_netherlands holland",
        "Belgium": "belgium",
        "Poland": "poland",
        "Sweden": "sweden",
        "Denmark": "denmark",
        "Norway": "norway",
        "Finland": "finland",
        "Austria": "austria",
        "Switzerland": "switzerland",
        "Greece": "greece",
        "Romania": "romania",
        "Czech Republic": "czech_republic czechia",
        "Ireland": "ireland",
        "Russia": "russia",
        "Ukraine": "ukraine",
        "Egypt": "egypt",
        "Jordan": "jordan",
        "Lebanon": "lebanon",
        "Iraq": "iraq",
        "Kuwait": "kuwait",
        "Bahrain": "bahrain",
        "Qatar": "qatar",
        "Oman": "oman",
        "Yemen": "yemen",
        "Morocco": "morocco",
        "Algeria": "algeria",
        "Tunisia": "tunisia",
        "Sudan": "sudan",
        "Ethiopia": "ethiopia",
        "Kenya": "kenya",
        "Tanzania": "tanzania",
        "Djibouti": "djibouti",
        "Nigeria": "nigeria",
        "Ghana": "ghana",
        "South Africa": "south_africa",
        "Japan": "japan",
        "South Korea": "south_korea korea republic_of_korea",
        "Taiwan": "taiwan",
        "Hong Kong": "hong_kong hongkong",
        "Vietnam": "vietnam viet_nam",
        "Thailand": "thailand",
        "Malaysia": "malaysia",
        "Singapore": "singapore",
        "Indonesia": "indonesia",
        "Philippines": "philippines",
        "Australia": "australia",
        "New Zealand": "new_zealand",
        "Canada": "canada",
        "Mexico": "mexico",
        "Brazil": "brazil",
        "Argentina": "argentina",
        "Chile": "chile",
        "Colombia": "colombia",
        "Peru": "peru",
        "Panama": "panama",
    }.items()
    for alias in (a.replace("_", " ") for a in aliases.split())
}

# City = CODES (airport and port codes) | other spellings
_CITIES = {
    "China": """Shanghai=PVG,SHA,CNSHA; Ningbo=NGB,CNNGB; Shenzhen=SZX,CNSZX; Yantian=CNYTN; Shekou=CNSHK;
        Guangzhou=CAN,CNCAN|canton; Nansha=CNNSA; Qingdao=TAO,CNTAO; Tianjin=TSN|xingang; Xiamen=XMN,CNXMN; Dalian=DLC;
        Beijing=PEK,PKX; Foshan; Dongguan; Yiwu; Hangzhou=HGH; Suzhou; Wuhan=WUH; Chengdu=CTU; Chongqing=CKG;
        Fuzhou=FOC; Zhongshan; Zhuhai; Nanjing=NKG; Changsha=CSX; Zhengzhou=CGO; Wenzhou; Xian=XIY|xi'an; Lianyungang""",
    "Hong Kong": "Hong Kong=HKG,HKHKG|hongkong",
    "Taiwan": "Taipei=TPE; Kaohsiung=KHH; Keelung",
    "Japan": "Tokyo=NRT,HND; Osaka=KIX; Yokohama; Kobe; Nagoya=NGO",
    "South Korea": "Seoul=ICN; Incheon; Busan=PUS,KRPUS|pusan",
    "Vietnam": "Ho Chi Minh City=SGN|ho chi minh,hcmc,saigon,cat lai; Hanoi=HAN; Haiphong=HPH|hai phong; Da Nang=DAD",
    "Thailand": "Bangkok=BKK; Laem Chabang=THLCH",
    "Malaysia": "Port Klang=MYPKG|klang; Kuala Lumpur=KUL; Penang=PEN; Tanjung Pelepas",
    "Singapore": "Singapore=SIN,SGSIN",
    "Indonesia": "Jakarta=CGK,IDJKT; Surabaya=SUB; Semarang; Batam",
    "Philippines": "Manila=MNL; Cebu=CEB",
    "India": """Mumbai=BOM|bombay; Nhava Sheva=INNSA|jnpt; Mundra=INMUN; Delhi=DEL|new delhi; Chennai=MAA|madras;
        Kolkata=CCU|calcutta; Bangalore=BLR|bengaluru; Hyderabad=HYD; Ahmedabad=AMD; Kochi=COK|cochin; Pune;
        Tuticorin; Kandla; Hazira; Ludhiana; Surat""",
    "Pakistan": "Karachi=KHI,PKKHI; Lahore=LHE; Islamabad=ISB; Port Qasim; Sialkot; Faisalabad",
    "Bangladesh": "Dhaka=DAC; Chittagong=CGP|chattogram",
    "Sri Lanka": "Colombo=CMB,LKCMB",
    "United Arab Emirates": """Dubai=DXB,DWC; Jebel Ali=AEJEA|jebal ali; Abu Dhabi=AUH; Sharjah=SHJ; Ajman;
        Ras Al Khaimah=RKT; Fujairah; Khalifa Port; Umm Al Quwain; Al Ain""",
    "Saudi Arabia": """Jeddah=JED,SAJED|jedda,jiddah; Riyadh=RUH,SARUH; Dammam=DMM,SADMM; Jubail; Al Khobar|khobar;
        Yanbu; Medina=MED|madinah; Mecca|makkah; Tabuk=TUU; King Abdullah Port; Jizan|jazan; Qassim; Abha; Hail; NEOM""",
    "Kuwait": "Kuwait City=KWI; Shuwaikh; Shuaiba",
    "Bahrain": "Manama=BAH; Khalifa Bin Salman Port",
    "Qatar": "Doha=DOH; Hamad Port|hamad",
    "Oman": "Muscat=MCT; Sohar; Salalah=SLL",
    "Iraq": "Baghdad=BGW; Umm Qasr; Basra=BSR|basrah; Erbil=EBL",
    "Jordan": "Amman=AMM; Aqaba=AQJ,JOAQJ",
    "Lebanon": "Beirut=BEY",
    "Egypt": "Cairo=CAI; Alexandria; Port Said; Damietta; Ain Sokhna|sokhna",
    "Turkey": "Istanbul=IST,SAW; Izmir=ADB; Mersin=TRMER; Ambarli; Gebze; Ankara=ESB; Bursa; Gemlik; Iskenderun",
    "Germany": "Hamburg=HAM,DEHAM; Bremerhaven=DEBRV; Frankfurt=FRA; Munich=MUC|münchen; Berlin=BER; Leipzig=LEJ; "
    "Cologne=CGN|köln; Stuttgart=STR; Dusseldorf=DUS|düsseldorf",
    "Netherlands": "Rotterdam=NLRTM; Amsterdam=AMS",
    "Belgium": "Antwerp=BEANR|antwerpen; Brussels=BRU; Liege=LGG|liège; Zeebrugge",
    "France": "Le Havre=FRLEH; Paris=CDG,ORY; Marseille=MRS|fos-sur-mer; Lyon=LYS",
    "Italy": "Genoa=ITGOA|genova; Milan=MXP,LIN|milano; La Spezia; Naples|napoli; Rome=FCO|roma; Venice|venezia; "
    "Livorno; Trieste; Gioia Tauro; Bologna=BLQ; Turin|torino",
    "Spain": "Barcelona=BCN,ESBCN; Valencia=VLC,ESVLC; Madrid=MAD; Algeciras; Bilbao=BIO",
    "Portugal": "Lisbon=LIS|lisboa; Leixoes; Sines; Porto=OPO",
    "Greece": "Piraeus=GRPIR; Athens=ATH; Thessaloniki=SKG",
    "Poland": "Gdansk=GDN; Gdynia; Warsaw=WAW",
    "Austria": "Vienna=VIE|wien",
    "Switzerland": "Zurich=ZRH|zürich; Basel=BSL; Geneva=GVA",
    "Sweden": "Gothenburg=GOT|göteborg; Stockholm=ARN",
    "Denmark": "Copenhagen=CPH; Aarhus",
    "Norway": "Oslo=OSL",
    "Finland": "Helsinki=HEL",
    "Romania": "Constanta; Bucharest=OTP",
    "Ireland": "Dublin=DUB",
    "United Kingdom": "London=LHR,LGW,STN; Felixstowe=GBFXT; Southampton=GBSOU; London Gateway=GBLGP; Manchester=MAN; "
    "Birmingham=BHX; Liverpool; Glasgow=GLA; East Midlands=EMA",
    "United States": """New York=JFK,USNYC; Newark=EWR; Los Angeles=LAX,USLAX; Long Beach=USLGB; Houston=IAH,USHOU;
        Chicago=ORD,USCHI; Miami=MIA; Savannah=SAV,USSAV; Atlanta=ATL; Dallas=DFW; Seattle=SEA; Oakland=OAK;
        San Francisco=SFO; Norfolk=ORF; Charleston=CHS; Baltimore=BWI; Boston=BOS; Memphis=MEM; Philadelphia=PHL;
        Tacoma; Detroit=DTW; Denver=DEN; Phoenix=PHX; New Orleans; Laredo""",
    "Canada": "Toronto=YYZ; Vancouver=YVR; Montreal=YUL,YMX|montréal; Halifax=YHZ; Calgary=YYC",
    "Mexico": "Mexico City=MEX; Manzanillo; Veracruz; Monterrey=MTY",
    "Brazil": "Santos=BRSSZ; Sao Paulo=GRU|são paulo; Rio de Janeiro=GIG",
    "Argentina": "Buenos Aires=EZE",
    "Chile": "Santiago=SCL; San Antonio Chile; Valparaiso",
    "Colombia": "Cartagena; Bogota=BOG|bogotá; Buenaventura",
    "Peru": "Callao; Lima=LIM",
    "Panama": "Colon Panama; Balboa; Panama City=PTY",
    "Morocco": "Casablanca=CMN; Tangier|tanger,tanger med",
    "Algeria": "Algiers=ALG|alger; Oran",
    "Tunisia": "Tunis=TUN; Rades",
    "Sudan": "Port Sudan; Khartoum=KRT",
    "Ethiopia": "Addis Ababa=ADD",
    "Djibouti": "Djibouti=JIB",
    "Kenya": "Mombasa=MBA,KEMBA; Nairobi=NBO",
    "Tanzania": "Dar es Salaam=DAR,TZDAR",
    "Nigeria": "Lagos=LOS|apapa,tin can; Onne; Abuja=ABV; Port Harcourt",
    "Ghana": "Tema; Accra=ACC",
    "South Africa": "Durban=DUR,ZADUR; Cape Town=CPT; Johannesburg=JNB; Port Elizabeth",
    "Australia": "Sydney=SYD; Melbourne=MEL; Brisbane=BNE; Fremantle; Perth=PER; Adelaide=ADL",
    "New Zealand": "Auckland=AKL; Tauranga",
}

CITIES: dict[str, tuple[str, str]] = {}  # lower-case name -> city, country
CODES: dict[str, tuple[str, str]] = {}  # PVG, CNSHA -> city, country
for _country, _listing in _CITIES.items():
    for _entry in _listing.split(";"):
        _head, _, _others = _entry.strip().partition("|")
        _city, _, _codes = (part.strip() for part in _head.partition("="))
        for _spelling in [_city, *_others.split(",")]:
            if _spelling.strip():
                CITIES[_spelling.strip().lower()] = (_city, _country)
        for _code in filter(None, _codes.split(",")):
            CODES[_code.strip()] = (_city, _country)
AIRPORTS = {code for code in CODES if len(code) == 3}


def country(text: str) -> Optional[str]:
    return COUNTRIES.get(" ".join(text.lower().split()).strip(" .,") or "") or COUNTRIES.get(text.lower().strip(" ,"))
