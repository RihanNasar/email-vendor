/** Where the ports and cities we recognise are, as [longitude, latitude]. The same places the server knows (app/ai/places.py). */
export type Point = [lng: number, lat: number];

const LIST = `
Shanghai 121.8 31.2;Ningbo 121.9 29.9;Shenzhen 114.1 22.5;Yantian 114.3 22.6;Shekou 113.9 22.5;Guangzhou 113.3 23.1;Nansha 113.6 22.7;Qingdao 120.3 36.1;Tianjin 117.8 39;Xiamen 118.1 24.5;Dalian 121.7 38.9;Beijing 116.4 39.9;Foshan 113.1 23;Dongguan 113.8 23;Yiwu 120.1 29.3;Hangzhou 120.2 30.3;Suzhou 120.6 31.3;Wuhan 114.3 30.6;Chengdu 104.1 30.7;Chongqing 106.6 29.6;Fuzhou 119.3 26.1;Zhongshan 113.4 22.5;Zhuhai 113.6 22.3;Nanjing 118.8 32.1;Changsha 113 28.2;Zhengzhou 113.6 34.7;Wenzhou 120.7 28;Xian 108.9 34.3;Lianyungang 119.4 34.7;
Hong Kong 114.2 22.3;Taipei 121.5 25;Kaohsiung 120.3 22.6;Keelung 121.7 25.1;Tokyo 139.8 35.6;Osaka 135.4 34.6;Yokohama 139.7 35.4;Kobe 135.2 34.7;Nagoya 136.9 35;Seoul 127 37.6;Incheon 126.6 37.5;Busan 129 35.1;
Ho Chi Minh City 106.7 10.8;Hanoi 105.8 21;Haiphong 106.7 20.9;Da Nang 108.2 16.1;Bangkok 100.5 13.7;Laem Chabang 100.9 13.1;Port Klang 101.4 3;Kuala Lumpur 101.7 3.1;Penang 100.3 5.4;Tanjung Pelepas 103.5 1.4;Singapore 103.8 1.3;Jakarta 106.9 -6.1;Surabaya 112.7 -7.2;Semarang 110.4 -7;Batam 104 1.1;Manila 121 14.6;Cebu 123.9 10.3;
Mumbai 72.9 19;Nhava Sheva 72.9 18.9;Mundra 69.7 22.8;Delhi 77.2 28.6;Chennai 80.3 13.1;Kolkata 88.3 22.5;Bangalore 77.6 13;Hyderabad 78.5 17.4;Ahmedabad 72.6 23;Kochi 76.2 10;Pune 73.9 18.5;Tuticorin 78.2 8.8;Kandla 70.2 23;Hazira 72.6 21.1;Ludhiana 75.9 30.9;Surat 72.8 21.2;Karachi 67 24.8;Lahore 74.3 31.5;Islamabad 73.1 33.7;Port Qasim 67.3 24.8;Sialkot 74.5 32.5;Faisalabad 73.1 31.4;Dhaka 90.4 23.8;Chittagong 91.8 22.3;Colombo 79.8 6.9;
Dubai 55.3 25.3;Jebel Ali 55 25;Abu Dhabi 54.4 24.5;Sharjah 55.4 25.4;Ajman 55.5 25.4;Ras Al Khaimah 55.9 25.8;Fujairah 56.4 25.2;Khalifa Port 54.7 24.8;Umm Al Quwain 55.6 25.6;Al Ain 55.7 24.2;Jeddah 39.2 21.5;Riyadh 46.7 24.7;Dammam 50.1 26.4;Jubail 49.7 27;Al Khobar 50.2 26.3;Yanbu 38.1 24.1;Medina 39.6 24.5;Mecca 39.8 21.4;Tabuk 36.6 28.4;King Abdullah Port 39.1 22.5;Jizan 42.6 16.9;Qassim 44 26.3;Abha 42.5 18.2;Hail 41.7 27.5;NEOM 35.3 28;Kuwait City 48 29.4;Shuwaikh 47.9 29.4;Shuaiba 48.2 29;Manama 50.6 26.2;Khalifa Bin Salman Port 50.7 26.2;Doha 51.5 25.3;Hamad Port 51.6 25;Muscat 58.4 23.6;Sohar 56.6 24.5;Salalah 54 16.9;Baghdad 44.4 33.3;Umm Qasr 47.9 30;Basra 47.8 30.5;Erbil 44 36.2;Amman 35.9 31.9;Aqaba 35 29.5;Beirut 35.5 33.9;
Cairo 31.2 30;Alexandria 29.9 31.2;Port Said 32.3 31.3;Damietta 31.8 31.4;Ain Sokhna 32.3 29.6;Istanbul 28.9 41;Izmir 27.1 38.4;Mersin 34.6 36.8;Ambarli 28.7 41;Gebze 29.4 40.8;Ankara 32.9 39.9;Bursa 29.1 40.2;Gemlik 29.1 40.4;Iskenderun 36.2 36.6;
Hamburg 10 53.5;Bremerhaven 8.6 53.6;Frankfurt 8.7 50.1;Munich 11.6 48.1;Berlin 13.4 52.5;Leipzig 12.4 51.3;Cologne 7 50.9;Stuttgart 9.2 48.8;Dusseldorf 6.8 51.2;Rotterdam 4.3 51.9;Amsterdam 4.9 52.4;Antwerp 4.4 51.2;Brussels 4.4 50.9;Liege 5.6 50.6;Zeebrugge 3.2 51.3;Le Havre 0.1 49.5;Paris 2.4 48.9;Marseille 5.3 43.3;Lyon 4.8 45.8;Genoa 8.9 44.4;Milan 9.2 45.5;La Spezia 9.8 44.1;Naples 14.3 40.8;Rome 12.5 41.9;Venice 12.3 45.4;Livorno 10.3 43.5;Trieste 13.8 45.6;Gioia Tauro 15.9 38.4;Bologna 11.3 44.5;Turin 7.7 45.1;Barcelona 2.2 41.4;Valencia -0.3 39.5;Madrid -3.7 40.4;Algeciras -5.4 36.1;Bilbao -3 43.3;Lisbon -9.1 38.7;Leixoes -8.7 41.2;Sines -8.9 37.9;Porto -8.6 41.2;Piraeus 23.6 37.9;Athens 23.7 38;Thessaloniki 22.9 40.6;Gdansk 18.7 54.4;Gdynia 18.5 54.5;Warsaw 21 52.2;Vienna 16.4 48.2;Zurich 8.5 47.4;Basel 7.6 47.6;Geneva 6.1 46.2;Gothenburg 11.9 57.7;Stockholm 18.1 59.3;Copenhagen 12.6 55.7;Aarhus 10.2 56.2;Oslo 10.7 59.9;Helsinki 25 60.2;Constanta 28.7 44.2;Bucharest 26.1 44.4;Dublin -6.2 53.3;London -0.1 51.5;Felixstowe 1.3 52;Southampton -1.4 50.9;London Gateway 0.5 51.5;Manchester -2.2 53.5;Birmingham -1.9 52.5;Liverpool -3 53.4;Glasgow -4.3 55.9;East Midlands -1.3 52.8;
New York -74 40.7;Newark -74.2 40.7;Los Angeles -118.2 33.8;Long Beach -118.2 33.8;Houston -95 29.7;Chicago -87.6 41.9;Miami -80.2 25.8;Savannah -81.1 32.1;Atlanta -84.4 33.7;Dallas -96.8 32.8;Seattle -122.3 47.6;Oakland -122.3 37.8;San Francisco -122.4 37.8;Norfolk -76.3 36.9;Charleston -79.9 32.8;Baltimore -76.6 39.3;Boston -71 42.4;Memphis -90 35.1;Philadelphia -75.2 40;Tacoma -122.4 47.3;Detroit -83 42.3;Denver -105 39.7;Phoenix -112.1 33.4;New Orleans -90.1 30;Laredo -99.5 27.5;Toronto -79.4 43.7;Vancouver -123.1 49.3;Montreal -73.6 45.5;Halifax -63.6 44.6;Calgary -114.1 51;Mexico City -99.1 19.4;Manzanillo -104.3 19.1;Veracruz -96.1 19.2;Monterrey -100.3 25.7;
Santos -46.3 -24;Sao Paulo -46.6 -23.5;Rio de Janeiro -43.2 -22.9;Buenos Aires -58.4 -34.6;Santiago -70.7 -33.4;San Antonio Chile -71.6 -33.6;Valparaiso -71.6 -33;Cartagena -75.5 10.4;Bogota -74.1 4.7;Buenaventura -77.1 3.9;Callao -77.2 -12.1;Lima -77 -12;Colon Panama -79.9 9.4;Balboa -79.6 8.9;Panama City -79.5 9;
Casablanca -7.6 33.6;Tangier -5.8 35.8;Algiers 3.1 36.8;Oran -0.6 35.7;Tunis 10.2 36.8;Rades 10.3 36.8;Port Sudan 37.2 19.6;Khartoum 32.5 15.6;Addis Ababa 38.8 9;Djibouti 43.1 11.6;Mombasa 39.7 -4.1;Nairobi 36.8 -1.3;Dar es Salaam 39.3 -6.8;Lagos 3.4 6.4;Onne 7.2 4.7;Abuja 7.5 9.1;Port Harcourt 7 4.8;Tema 0 5.6;Accra -0.2 5.6;Durban 31 -29.9;Cape Town 18.4 -33.9;Johannesburg 28 -26.2;Port Elizabeth 25.6 -34;
Sydney 151.2 -33.9;Melbourne 144.9 -37.8;Brisbane 153.1 -27.4;Fremantle 115.7 -32.1;Perth 115.9 -31.9;Adelaide 138.6 -34.9;Auckland 174.8 -36.8;Tauranga 176.2 -37.7`;

const ALSO: Record<string, string> = {
  jnpt: "nhava sheva", bombay: "mumbai", "new delhi": "delhi", madras: "chennai", calcutta: "kolkata", bengaluru: "bangalore", cochin: "kochi",
  saigon: "ho chi minh city", hcmc: "ho chi minh city", "cat lai": "ho chi minh city", canton: "guangzhou", xingang: "tianjin", pusan: "busan", klang: "port klang",
  jedda: "jeddah", jiddah: "jeddah", makkah: "mecca", madinah: "medina", khobar: "al khobar", jazan: "jizan", hamad: "hamad port", sokhna: "ain sokhna", basrah: "basra",
  chattogram: "chittagong", genova: "genoa", milano: "milan", napoli: "naples", apapa: "lagos", "tanger med": "tangier", "fos-sur-mer": "marseille",
};

const PLACES = new Map<string, Point>(
  LIST.split(";").map((entry) => {
    const [, name, lng, lat] = /^\s*(.+?) (-?[\d.]+) (-?[\d.]+)\s*$/.exec(entry)!;
    return [name.toLowerCase(), [Number(lng), Number(lat)]];
  }),
);

/** "Jebel Ali Port, UAE" finds Jebel Ali. Null when we do not know the place: better no map than a wrong one. */
export function locate(name?: string | null): Point | null {
  if (!name) return null;
  const clean = name.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  for (const part of [clean, ...clean.split(/[,(/]/)]) {
    const key = part.replace(/[).]/g, "").replace(/\s+/g, " ").trim();
    for (const form of [key, key.replace(/ (sea)?port$| airport$| city$/, ""), key.replace(/^port of /, "")]) {
      const found = PLACES.get(ALSO[form] ?? form);
      if (found) return found;
    }
  }
  return null;
}

