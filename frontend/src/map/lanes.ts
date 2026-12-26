/** How cargo gets from A to B on the map: ships follow the usual sea lanes, planes the shortest line, trucks go straight. */
import type { Point } from "./places";

export type Mode = "sea" | "air" | "road" | "rail";

/** Turning points at sea. Between two that are joined there is open water. */
const NODES: Record<string, Point> = {
  yellow: [121.8, 37.7], bohai: [119.2, 38.6], qingdao: [121.4, 35.4], shanghai: [123, 31], zhoushan: [122.9, 29.6], taiwan: [119.6, 24.4], hongkong: [114.4, 21.6], hainan: [112.8, 17], tonkin: [107.6, 19.8], vietnam: [111, 11.4],
  saigon: [107.4, 9.8], siam: [101, 11.4], natuna: [106.4, 4.2], singapore: [104.6, 1.3], malacca: [102.2, 2], klang: [100.7, 3.2], penang: [99, 5.5], aceh: [94.9, 6.3], lanka: [80.6, 5.5], colombo: [79.3, 6.6], malabar: [75.4, 9.8], mannar: [78.1, 7.9],
  bengal: [85, 12.5], chennai: [80.9, 13], hooghly: [88.6, 20.6], chittagong: [91.4, 21.4], mumbai: [72, 18.8], khambhat: [71.6, 20.4], kutch: [68.6, 22.4], karachi: [66.6, 24.4], arabian: [63, 14], oman: [59.8, 23.7], hormuz: [56.6, 26.45], gulf: [54.2, 25.6], qatar: [52.2, 26.4], bahrain: [50.9, 27], kuwait: [49, 28.8], basra: [48.8, 29.6],
  salalah: [54.3, 16], socotra: [52, 13], aden: [46, 12.2], bab: [43.3, 12.5], djibouti: [43.3, 11.8], redsouth: [41.3, 15.9], redmid: [38.4, 20.4], yanbu: [37.2, 23.6], rednorth: [34.6, 27], aqaba: [34.6, 28.4], suez: [32.55, 29.7], canal: [32.35, 30.6], portsaid: [32.3, 31.6],
  levant: [34.4, 33.6], mersin: [34.4, 36], cyprus: [30.6, 33.8], crete: [25, 34.2], aegean: [24.6, 37.4], dardanelles: [25.8, 40], marmara: [28, 40.8], bosporus: [29.15, 41.35], blacksea: [30, 43.4], thessaloniki: [23.6, 39.8],
  malta: [15.4, 35.8], messina: [15.4, 38.2], ionian: [18.8, 38], adriatic: [17.4, 41.6], venice: [13.2, 44.9], sicily: [11, 37.7], sardinia: [9.6, 40.4], naples: [13.4, 40.3], liguria: [9, 43.7], lion: [4.8, 42.6], balearic: [1.4, 40], alboran: [-2, 36.2], gibraltar: [-5.7, 35.95],
  sagres: [-9.6, 36.6], lisbon: [-9.8, 38.7], finisterre: [-9.9, 43.6], biscay: [-4, 44.6], ushant: [-5.8, 48.8], channel: [-1, 50.1], dover: [1.5, 51], thames: [1.9, 51.7], holland: [3.6, 52.2], bight: [7.9, 54.1], skagen: [10.7, 57.9], kattegat: [11.5, 56.6], sound: [12.65, 55.3], baltic: [18.2, 55.6], gotland: [19.8, 58.6], finland: [24, 59.7], oslo: [10.6, 59],
  celtic: [-6.4, 51], irish: [-4.6, 53.6], clyde: [-5.8, 55.2], morocco: [-9.6, 33.4], canaries: [-16, 28], dakar: [-18.6, 14.6], liberia: [-10, 4], guinea: [2, 4.4], niger: [6.6, 3.8], angola: [9, -12], cape: [17.6, -35], agulhas: [26, -35], durban: [31.8, -30.2], mozambique: [41.6, -16.6], madagascar: [50.4, -27], dar: [40, -6.6], mombasa: [40.4, -4], somalia: [51.6, 3], horn: [52.6, 11.6],
  azores: [-32, 41], banks: [-52, 42.4], halifax: [-63.2, 44], boston: [-69.6, 41.4], newyork: [-73.2, 40.2], delaware: [-74.2, 38.4], norfolk: [-75, 36.6], charleston: [-79, 32.2], bahamas: [-74.6, 25.6], florida: [-79.8, 26], keys: [-81.4, 24.2], gulfmex: [-88, 26.6], houston: [-94.4, 29], orleans: [-89.4, 28.8], veracruz: [-95.4, 19.8], yucatan: [-85.6, 21.8],
  windward: [-74, 19.8], caribbean: [-76, 14], cartagena: [-76, 10.8], colon: [-79.9, 9.7], gatun: [-79.75, 9.2], panama: [-79.5, 8.2], mariato: [-81.2, 6.8], choco: [-78, 4], peru: [-81.8, -5], callao: [-78, -12.3], chile: [-72.6, -33.2], mexico: [-105.4, 18.4], baja: [-115.6, 27.6], losangeles: [-118.6, 33.4], sanfrancisco: [-123.2, 37.6], juandefuca: [-125.2, 48.4], puget: [-123, 48.3],
  recife: [-34, -7.6], santos: [-45.8, -24.9], rio: [-42.4, -23.6], plate: [-55, -35.8], guiana: [-50, 6.4],
  busan: [129.6, 34.6], incheon: [125.4, 36.6], jeju: [126, 33], osaka: [135.2, 33.2], tokyo: [140, 34.6], pacificw: [165, 44], pacifice: [-160, 48], manila: [119.8, 14.2], visayas: [122, 9.4], sulu: [124.2, 9.6], luzon: [121, 20.4],
  sunda: [105.6, -6.2], java: [108.6, -5.4], surabaya: [112.9, -6.4], karimata: [107.6, -2], lombok: [115.8, -9.6], lombokn: [116, -6.6], indian: [84, -4], perth: [115, -32], northwest: [113, -22], leeuwin: [114.6, -35.4], bightau: [130, -37], adelaide: [137.6, -36.4], bass: [145, -39.4], melbourne: [144.6, -38.6], gabo: [150.4, -38], sydney: [151.8, -34], brisbane: [154, -27], tasman: [168, -34.6], auckland: [175.6, -36.2], tauranga: [176.6, -37],
};

const JOINS = `bohai yellow;yellow qingdao;yellow incheon;qingdao shanghai;qingdao jeju;shanghai zhoushan;zhoushan taiwan;shanghai jeju;taiwan hongkong;hongkong hainan;hainan tonkin;hainan vietnam;vietnam saigon;vietnam natuna;saigon natuna;saigon siam;siam natuna;natuna singapore;hongkong luzon;hongkong manila;
singapore malacca;malacca klang;klang penang;penang aceh;aceh lanka;aceh bengal;aceh hooghly;lanka colombo;lanka mannar;colombo mannar;lanka bengal;bengal chennai;bengal hooghly;chennai lanka;hooghly chittagong;chittagong aceh;colombo malabar;lanka arabian;malabar mumbai;malabar arabian;mumbai khambhat;mumbai kutch;mumbai arabian;mumbai oman;kutch karachi;kutch oman;karachi oman;khambhat kutch;
oman hormuz;hormuz gulf;gulf qatar;qatar bahrain;bahrain kuwait;kuwait basra;oman arabian;oman salalah;arabian socotra;socotra aden;salalah socotra;salalah aden;lanka socotra;aden bab;bab djibouti;aden djibouti;bab redsouth;redsouth redmid;redmid yanbu;yanbu rednorth;rednorth aqaba;rednorth suez;suez canal;canal portsaid;
portsaid levant;portsaid cyprus;levant mersin;cyprus mersin;cyprus crete;portsaid crete;crete aegean;aegean dardanelles;aegean thessaloniki;thessaloniki dardanelles;dardanelles marmara;marmara bosporus;bosporus blacksea;crete malta;crete ionian;ionian adriatic;adriatic venice;ionian messina;ionian malta;malta sicily;messina naples;naples sardinia;sicily sardinia;sicily naples;sardinia liguria;liguria lion;sardinia lion;lion balearic;balearic alboran;sicily alboran;alboran gibraltar;sicily balearic;
gibraltar sagres;sagres lisbon;lisbon finisterre;finisterre biscay;finisterre ushant;biscay ushant;ushant channel;channel dover;dover thames;dover holland;thames holland;holland bight;bight skagen;skagen kattegat;skagen oslo;kattegat sound;sound baltic;baltic gotland;gotland finland;ushant celtic;celtic irish;irish clyde;finisterre celtic;
gibraltar morocco;sagres morocco;morocco canaries;canaries dakar;dakar liberia;liberia guinea;guinea niger;liberia angola;niger angola;angola cape;dakar cape;cape agulhas;agulhas durban;durban mozambique;durban madagascar;madagascar indian;madagascar lanka;mozambique dar;dar mombasa;mombasa somalia;somalia horn;horn aden;horn socotra;somalia lanka;agulhas madagascar;
sagres azores;finisterre azores;ushant banks;azores banks;banks halifax;halifax boston;banks boston;boston newyork;newyork delaware;delaware norfolk;norfolk charleston;charleston florida;florida keys;keys gulfmex;gulfmex houston;gulfmex orleans;gulfmex veracruz;keys yucatan;yucatan colon;azores bahamas;sagres bahamas;bahamas florida;bahamas windward;norfolk bahamas;newyork bahamas;windward caribbean;caribbean cartagena;caribbean colon;cartagena colon;colon gatun;gatun panama;panama mariato;mariato choco;panama choco;choco peru;mariato peru;peru callao;callao chile;mariato mexico;mexico baja;baja losangeles;losangeles sanfrancisco;sanfrancisco juandefuca;juandefuca puget;
canaries recife;dakar recife;recife rio;rio santos;santos plate;recife guiana;guiana caribbean;cape santos;cape plate;
jeju busan;busan osaka;osaka tokyo;shanghai osaka;busan pacificw;tokyo pacificw;pacificw pacifice;pacifice juandefuca;pacifice sanfrancisco;pacifice losangeles;luzon tokyo;luzon taiwan;luzon manila;manila vietnam;manila natuna;manila visayas;visayas sulu;incheon jeju;
singapore karimata;karimata java;java sunda;java surabaya;surabaya lombokn;lombokn lombok;sunda indian;indian lanka;indian madagascar;sunda northwest;lombok northwest;northwest perth;perth leeuwin;leeuwin bightau;bightau adelaide;adelaide bass;bightau bass;bass melbourne;bass gabo;gabo sydney;sydney brisbane;sydney tasman;tasman auckland;auckland tauranga;perth indian`;

const rad = Math.PI / 180;
export function distance([x1, y1]: Point, [x2, y2]: Point): number {
  const a = Math.sin(((y2 - y1) * rad) / 2) ** 2 + Math.cos(y1 * rad) * Math.cos(y2 * rad) * Math.sin(((x2 - x1) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.min(1, Math.sqrt(a)));
}

const JOINED = new Map<string, string[]>();
for (const pair of JOINS.split(";")) {
  const [a, b] = pair.trim().split(" ");
  JOINED.set(a, [...(JOINED.get(a) ?? []), b]);
  JOINED.set(b, [...(JOINED.get(b) ?? []), a]);
}

const nearest = (at: Point) => Object.keys(NODES).reduce((best, name) => (distance(NODES[name], at) < distance(NODES[best], at) ? name : best));

function seaPath(from: Point, to: Point): Point[] {
  const [start, end] = [nearest(from), nearest(to)];
  const cost = new Map([[start, 0]]);
  const before = new Map<string, string>();
  const open = new Set([start]);
  while (open.size) {
    const at = [...open].reduce((a, b) => (cost.get(a)! <= cost.get(b)! ? a : b));
    if (at === end) break;
    open.delete(at);
    for (const next of JOINED.get(at) ?? []) {
      const total = cost.get(at)! + distance(NODES[at], NODES[next]);
      if (total < (cost.get(next) ?? Infinity)) { cost.set(next, total); before.set(next, at); open.add(next); }
    }
  }
  const names = [end];
  while (before.has(names[0])) names.unshift(before.get(names[0])!);
  return [from, ...names.map((n) => NODES[n]), to];
}

/** The shortest line over the globe, which bends on a flat map. */
function arc([x1, y1]: Point, [x2, y2]: Point): Point[] {
  const xyz = (x: number, y: number) => [Math.cos(y * rad) * Math.cos(x * rad), Math.cos(y * rad) * Math.sin(x * rad), Math.sin(y * rad)];
  const [a, b] = [xyz(x1, y1), xyz(x2, y2)];
  const angle = Math.acos(Math.max(-1, Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2])));
  if (angle < 0.01) return [[x1, y1], [x2, y2]];
  return Array.from({ length: 25 }, (_, i) => {
    const [p, q] = [Math.sin((1 - i / 24) * angle) / Math.sin(angle), Math.sin((i / 24) * angle) / Math.sin(angle)];
    const [x, y, z] = [0, 1, 2].map((k) => a[k] * p + b[k] * q);
    return [Math.atan2(y, x) / rad, Math.atan2(z, Math.hypot(x, y)) / rad];
  });
}

/** Points along the way. Longitudes run on past 180 instead of jumping, so a Pacific crossing stays one line. */
export function lanePath(from: Point, to: Point, mode?: Mode | null): Point[] {
  const points = mode === "air" ? arc(from, to) : mode === "sea" ? seaPath(from, to) : [from, to];
  let shift = 0;
  return points.map(([x, y], i) => {
    if (i > 0) { const jump = x - points[i - 1][0]; if (jump > 180) shift -= 360; else if (jump < -180) shift += 360; }
    return [x + shift, y];
  });
}
