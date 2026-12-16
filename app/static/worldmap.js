'use strict';
/* Weltkarte: VPN-Teilnehmer, Gegenstellen aus ntopng und Zugriffe auf díktyo, als leuchtende Punkte auf einer Punktkarte mit
   animierten Bögen vom eigenen Standort. Die Umrisse der Kontinente sind eine eigene, grobe Vereinfachung (Länge, Breite) –
   für eine Punktkarte mit 2°-Raster reicht das, und es braucht keine fremden Kartendaten. */

const WM_LAND = [
  // Nordamerika
  [[-168, 65.5], [-165, 68.5], [-156, 71.3], [-140, 69.6], [-128, 70.2], [-117, 68.9], [-108, 68], [-96, 68.5], [-94, 71.8], [-88, 68.5], [-94, 61], [-92.5, 57],
    [-85, 55], [-82, 52.5], [-79.5, 54.5], [-78, 58.5], [-78, 62.5], [-73, 62], [-70, 61], [-65, 60], [-64.5, 58], [-61.5, 56], [-57.5, 52.5], [-56, 51.5],
    [-59.5, 47.5], [-64.5, 49], [-66, 45], [-70, 43.5], [-70.5, 41.8], [-74, 40.5], [-76, 37], [-75.5, 35.2], [-78, 33.8], [-81, 31.5], [-81, 29.5], [-80, 26],
    [-80.4, 25], [-81.7, 26.5], [-82.8, 28], [-84, 30], [-88, 30.3], [-90, 29], [-94, 29.6], [-97.2, 27.6], [-97.5, 24], [-97.5, 21.5], [-96, 19], [-94.5, 18.2],
    [-91, 19], [-90.5, 21], [-87, 21.5], [-87.5, 18.5], [-88.3, 16], [-84, 15.8], [-83.2, 15], [-83.7, 11], [-81.8, 9], [-79.5, 9.5], [-77.3, 8.4], [-80, 7.3],
    [-83, 8.2], [-85.7, 10], [-87.5, 13], [-91.5, 14], [-94.5, 16], [-96.5, 15.7], [-101, 17.3], [-105.5, 20], [-105.3, 21.8], [-106.4, 23.2], [-108.9, 25.5],
    [-111, 28], [-112.8, 30], [-114.8, 31.8], [-114.3, 30], [-113, 28.2], [-111.5, 26], [-110.3, 24.2], [-109.9, 23], [-111.7, 24.6], [-112.2, 26], [-114.2, 27.8],
    [-115.7, 30], [-116.8, 31.9], [-117.2, 32.6], [-118.5, 34], [-120.6, 34.6], [-121.9, 36.6], [-122.5, 37.8], [-123.8, 39.8], [-124.3, 42], [-124, 46.2],
    [-124.7, 48.4], [-123, 49], [-127.5, 50.5], [-130.5, 54], [-133, 57.2], [-136.5, 58.5], [-139.8, 59.8], [-146, 60.6], [-151.5, 59.2], [-154, 57.5],
    [-158, 56.5], [-162.5, 55], [-157.5, 58.6], [-162, 59.9], [-165, 60.8], [-164.5, 63.2], [-161, 64.5], [-166, 64.6]],
  [[-80, 73.5], [-72, 72], [-66, 69], [-62, 66.5], [-65, 63], [-71, 62.8], [-74, 64.5], [-78, 64.5], [-73.5, 67.5], [-81, 69], [-88, 70.2], [-85, 73.5]],
  [[-124, 71.5], [-118, 76.5], [-100, 78], [-92, 80.5], [-75, 83], [-62, 82.2], [-72, 78.5], [-80, 76], [-92, 74.5], [-98, 72.5], [-105, 69.5], [-114, 69], [-120, 70]],
  // Grönland, Island
  [[-73, 78], [-66, 81.5], [-50, 82.5], [-30, 83.5], [-20, 82], [-18, 78], [-20, 75], [-22, 71], [-25, 69.5], [-32, 68.2], [-40, 65.5], [-43, 60], [-48, 61],
    [-51, 64], [-53, 67], [-54, 70.5], [-56, 73.5], [-60, 76], [-68, 77]],
  [[-24, 65.5], [-22, 66.4], [-16, 66.5], [-13.5, 65.2], [-15, 64.3], [-19, 63.4], [-22.5, 63.8]],
  // Karibik
  [[-84.9, 21.9], [-82, 23.2], [-77.5, 21.8], [-74.2, 20.2], [-77.7, 19.9], [-81, 21.8]],
  [[-74.4, 18.5], [-72.8, 19.9], [-69.9, 19.6], [-68.4, 18.6], [-71, 18], [-72.8, 18.2]],
  // Südamerika
  [[-77.3, 8.4], [-75.5, 10.5], [-72, 12], [-71.5, 10.8], [-68, 10.5], [-64, 10.6], [-61, 10.6], [-60, 8.5], [-57, 6], [-52.5, 5], [-51, 4], [-50, 1.8],
    [-48.5, -1], [-44.5, -2.5], [-40, -2.9], [-37, -4.9], [-35.2, -6], [-34.8, -8], [-37, -11], [-39, -14], [-39, -17.8], [-40.5, -20.5], [-42, -23], [-45, -23.8],
    [-48.5, -26], [-49, -28.6], [-51, -31], [-53, -33.8], [-55, -35], [-58, -34.5], [-57, -36.5], [-58, -38.5], [-62, -39], [-62.5, -41], [-65, -42.5],
    [-65.5, -45], [-67.5, -46.5], [-66, -48], [-69, -51], [-68.5, -53], [-66.5, -55], [-70, -55.2], [-74, -52.5], [-75.5, -48], [-74, -45], [-73.5, -41.5],
    [-73.6, -37], [-71.7, -32], [-71.5, -28], [-70.5, -24], [-70.2, -18.5], [-71.5, -17.2], [-76, -14], [-77.5, -11.5], [-79.5, -7.5], [-81.2, -5.5],
    [-80.3, -3.4], [-80, -1], [-80.1, 1], [-78.8, 1.6], [-77.5, 4], [-77.4, 6.5]],
  // Europa
  [[-9.5, 37], [-8.9, 42.5], [-9.3, 43.2], [-1.5, 43.4], [-1.2, 46], [-4.6, 48], [-1.6, 48.7], [1.5, 50.1], [4, 51.5], [5, 53.4], [8.5, 53.6], [8.6, 55.5],
    [8.1, 57], [10.5, 57.7], [10.6, 56.2], [10, 54.5], [14, 54], [18.5, 54.6], [21, 55], [21, 57], [24, 57.5], [23.5, 59.2], [28, 59.6], [30, 60], [28, 60.6],
    [22.6, 60], [21.3, 61.5], [21.5, 63.3], [25.5, 65], [22.5, 65.8], [21, 64.5], [19, 63.5], [17.5, 62.2], [17.2, 60.6], [18.8, 59.8], [16.5, 57], [15.5, 56.1],
    [13, 55.4], [12.5, 56.5], [11.5, 58.5], [10.5, 59.5], [8, 58], [5.5, 58.8], [5, 61], [5.2, 62.6], [8.5, 63.6], [12.5, 66], [15, 68.3], [19, 70], [23.5, 70.8],
    [28, 71], [31, 70.3], [33, 69.3], [36, 69.1], [41, 67.4], [40, 66], [44, 66.3], [44, 68.5], [53, 68.3], [59, 68.8], [60, 69.5], [60, 55], [52, 47.5],
    [47.5, 46], [46, 44.5], [41.5, 42.5], [38, 44.5], [36.5, 45.3], [34, 44.4], [33, 45.5], [31, 46.6], [30, 45.5], [29.5, 44.5], [28, 43.5], [28, 41.8],
    [29, 41.1], [26, 40.5], [23, 40.5], [24, 38], [23, 36.5], [21.7, 36.8], [21, 38.5], [19.5, 40.2], [19.4, 41.8], [16, 43.5], [13.7, 45.6], [12.3, 45.3],
    [12.5, 44], [14, 42], [16.5, 41], [18.5, 40.2], [17, 39], [16.5, 38], [15.7, 38], [15.8, 40], [13, 41.2], [11, 42.5], [10, 44], [8.7, 44.4], [7, 43.6],
    [4.5, 43.4], [3, 42.5], [3.2, 41.9], [0.8, 41], [0, 39.5], [-0.5, 38.3], [-2.2, 36.7], [-5.5, 36], [-6.4, 36.8], [-7.5, 37.2], [-8.9, 37]],
  [[-5.7, 50], [-3, 50.6], [1.4, 51.2], [1.7, 52.7], [0.2, 53.5], [-0.5, 54.5], [-1.8, 55.6], [-2, 57.6], [-3.5, 58.6], [-5, 58.6], [-6.2, 57.5], [-5.6, 56],
    [-4.8, 55], [-3.2, 54.9], [-3.4, 54], [-3, 53.3], [-4.6, 52.8], [-4.2, 52], [-5.2, 51.7], [-3.4, 51.4]],
  [[-6, 52.2], [-6, 54], [-5.6, 55], [-7.3, 55.4], [-8.5, 54.4], [-10, 54], [-10, 52], [-9.5, 51.5], [-8, 51.8]],
  [[12.4, 38], [15.6, 38.3], [15.1, 36.7], [12.5, 37.5]],
  [[8.4, 39], [9.7, 39.1], [9.6, 41], [9.4, 43], [8.6, 42.4], [8.2, 40.6]],
  [[11, 78.5], [16, 80], [27, 80.2], [22, 77.5], [16, 76.6]],
  [[52, 71.5], [55, 73.5], [58, 75.8], [68, 76.9], [60, 74.5], [57, 71]],
  // Afrika, Madagaskar
  [[-5.9, 35.8], [-2, 35.1], [1, 36.5], [3, 36.9], [8.6, 36.9], [10.2, 37.2], [11, 36.8], [10.1, 34.3], [11.1, 33.2], [15.2, 32.3], [19.9, 30.9], [20.1, 32.2],
    [23, 32.6], [25, 31.8], [29, 30.9], [32.3, 31.3], [34.2, 31.3], [34.9, 29.5], [33.6, 27], [35.5, 24], [37.3, 21], [38.5, 18], [39.7, 15.3], [41.2, 14.5],
    [43.3, 12.5], [44, 11], [48, 11.2], [51.2, 11.9], [51, 10.4], [49.5, 6.5], [47.5, 4], [44, 0], [41, -2], [39.2, -4.6], [39.4, -7], [39.6, -10], [40.5, -12],
    [40.6, -15], [37, -17.5], [35, -20.5], [35.5, -23], [33, -25.5], [32.8, -27], [32.4, -28.6], [30.5, -31], [27.5, -33.5], [25.6, -34], [22, -34.2],
    [20, -34.8], [18.5, -34.2], [18.2, -32], [17.2, -29], [15.3, -27], [14.5, -23], [13.5, -20.5], [11.8, -17.3], [12, -13], [13.6, -11], [12.3, -6.2],
    [11.8, -4.5], [9.3, -1], [9.5, 2.5], [9.7, 4], [8.5, 4.5], [6.2, 4.3], [4.5, 6.3], [2, 6.3], [-1, 5], [-3, 5.1], [-7.5, 4.4], [-9.5, 5.5], [-11.5, 6.9],
    [-13.2, 8.5], [-15, 10.8], [-16.7, 12.4], [-17.4, 14.7], [-16.5, 16.2], [-16.1, 18.5], [-17, 21], [-16, 23.7], [-14.5, 26], [-13, 27.7], [-9.8, 29.8],
    [-9.6, 32.2], [-6.8, 34]],
  [[49.3, -12], [50.4, -15.5], [49.5, -17.5], [47, -24.8], [45.2, -25.6], [43.6, -23.5], [43.2, -21.5], [44.4, -19], [44, -16.8], [46.3, -15.7], [47.9, -13.6]],
  // Asien
  [[26.2, 40.1], [29, 41.1], [31.3, 41.2], [35, 42], [38, 41], [41.6, 41.6], [44, 43], [47.5, 43], [49.5, 40.4], [49, 38], [50.5, 37], [53.9, 37.2], [53, 40.8],
    [52.7, 42.5], [51.2, 44.5], [53, 45.3], [51.5, 46.8], [52, 47.5], [60, 55], [60, 69.5], [66, 69], [69, 72.5], [73, 68.5], [80, 72.5], [87, 74], [100, 76.5],
    [105, 77.7], [113, 73.5], [125, 73.5], [130, 71], [140, 72.5], [150, 71.5], [160, 69.7], [170, 69.8], [180, 68.8], [180, 65], [178, 64.5], [174, 61.8],
    [170, 60], [163, 59.8], [162, 57.8], [163, 56], [160, 53], [158, 51.2], [156.7, 51], [156, 53.5], [155.6, 57], [157, 57.8], [160, 61], [154, 59.2],
    [148, 59.3], [143, 59.3], [140.5, 58], [137, 54], [141, 52.5], [140.5, 48], [138, 46], [135, 43.3], [132, 43], [130, 42.3], [129.5, 40.8], [128, 39.5],
    [129.4, 37], [129.2, 35.2], [126.5, 34.4], [126.3, 36.8], [126, 37.8], [125, 39.5], [122, 40.5], [121.2, 40.9], [119, 39.2], [117.7, 38.8], [119, 37.2],
    [122.5, 37.3], [120.3, 36], [119.2, 34.8], [120.8, 32.6], [121.9, 30.9], [122, 29.7], [120.7, 27.5], [119.5, 25.5], [118, 24.4], [116.5, 22.9], [114, 22.3],
    [111, 21.5], [110.4, 20.3], [109.7, 21.6], [108, 21.6], [106.6, 20.3], [105.8, 18.8], [107, 16.6], [108.8, 15.3], [109.3, 12.6], [108.5, 11], [106.5, 10.4],
    [104.8, 8.6], [104.6, 10.4], [102.9, 11.8], [100.9, 12.7], [100, 13.4], [99.2, 10.3], [100.3, 7.5], [101.3, 6.9], [103.4, 4.8], [103.5, 2.7], [104.2, 1.4],
    [103.5, 1.3], [101.3, 2.9], [100.4, 5.3], [98.3, 8.1], [98.6, 10], [98.5, 13], [97.7, 16.5], [94.5, 16], [94.3, 18.8], [92.3, 20.7], [91.8, 22.4], [90.5, 22],
    [88.8, 21.6], [86.9, 20.6], [85, 19.4], [82.3, 16.6], [80.2, 15.2], [80.3, 13], [79.8, 10.3], [78.2, 8.9], [77.5, 8.1], [76.3, 9.8], [75.2, 12.5],
    [74.5, 14.8], [73.3, 17.8], [72.8, 19.5], [72.6, 21.3], [70.4, 20.9], [69, 22.4], [68.6, 23.7], [66.8, 25.3], [64, 25.3], [61.5, 25.1], [57.6, 25.7],
    [56.5, 27.1], [54.5, 26.6], [51.7, 27.9], [50.3, 30], [48.5, 30], [48.8, 27.5], [50.2, 26.2], [51.5, 25.3], [51.6, 24.2], [54, 24.1], [56, 26], [56.4, 24.9],
    [58.6, 23.6], [59.8, 22.5], [58.5, 20.4], [57.8, 19], [56.6, 18.2], [55.2, 17.5], [52.2, 16], [49.5, 14.6], [45, 12.8], [43.5, 12.7], [42.8, 14.5],
    [42.7, 16.7], [41.2, 19], [39.2, 21.4], [38.4, 23.7], [37.3, 25.5], [35.6, 28], [34.9, 29.5], [34.5, 31.5], [35, 32.8], [35.9, 35], [36, 36.2], [34.5, 36.8],
    [32.5, 36.1], [30.5, 36.6], [28, 36.8], [27.3, 37.5], [26.4, 38.4]],
  [[-180, 68.8], [-174, 67], [-170, 66], [-172, 64.5], [-180, 65]],
  [[79.9, 9.8], [81.9, 7.5], [81.3, 6.1], [80, 6]],
  [[121, 25.2], [122, 25], [120.8, 21.9], [120.1, 23]],
  [[129.8, 33], [131.3, 31.4], [132.3, 33.9], [135, 33.5], [136.9, 34.3], [139.8, 34.9], [140.9, 35.7], [141, 38.3], [142, 39.5], [141.4, 41.4], [140, 40.5],
    [139.8, 38], [137.3, 36.9], [136, 35.8], [133, 35.5], [131, 34.4]],
  [[140, 41.5], [141, 43.2], [141.8, 45.4], [144.5, 44], [145.5, 43.3], [143.3, 42], [141.6, 42.6]],
  [[142, 46], [143.5, 46.5], [143, 49.2], [144.5, 49], [143, 54], [142.5, 54.3], [142, 51.8], [141.9, 48.5]],
  [[120.6, 18.5], [122.3, 18.5], [124, 13], [126.5, 7.3], [125.5, 5.8], [122, 7], [119.8, 10.5], [120.5, 14.5]],
  // Indonesien, Neuguinea
  [[95.3, 5.6], [97.5, 5.2], [100.4, 2.2], [104.5, -1.3], [106, -3.2], [105.8, -5.8], [104.6, -5.9], [102.3, -4], [100.3, -0.8], [98.7, 1.7]],
  [[105.3, -6.8], [106.4, -6], [110.4, -6.9], [114.5, -7.7], [114.5, -8.7], [110, -8.2], [106.5, -7.4]],
  [[109, 1.5], [109.6, 2], [113, 3.2], [116, 6.5], [117.5, 6.6], [119, 5], [118, 2.2], [117.5, 0.5], [116.5, -2.5], [116, -4], [114.5, -4], [111, -3], [110, -1.5]],
  [[119.5, -5.5], [120.5, -2.5], [120, 0.5], [121, 1.3], [124.8, 1.5], [121.5, -1], [123.3, -4.8], [121.5, -4.6], [120.5, -5.6]],
  [[131, -1.2], [134, -0.9], [138, -1.6], [141, -2.6], [145.5, -4.4], [147.5, -6.2], [150.5, -10.5], [147, -10], [144, -7.7], [141, -9.1], [138, -8.4],
    [137.8, -5.3], [133, -4], [132, -2.8]],
  // Australien, Neuseeland
  [[113.5, -22], [114, -26.5], [115, -30.5], [115, -34], [117.9, -35.1], [122, -34], [124, -33], [126, -32.3], [129, -31.6], [131.2, -31.5], [134, -32.8],
    [135.8, -34.8], [137.8, -33], [138, -35.5], [140, -37.5], [143.5, -38.8], [146.3, -39.1], [148, -37.8], [150, -37.4], [151.3, -33.8], [153.1, -30.6],
    [153.6, -28], [153, -25.3], [150.8, -22.5], [149.5, -21.6], [146.3, -19], [145.4, -15], [143.6, -14], [142.5, -10.7], [141.6, -12.6], [141.5, -16.5],
    [140.5, -17.7], [139.3, -17.3], [136.8, -15.9], [135.5, -14.9], [136.9, -12.3], [135.7, -11.9], [132.6, -11.5], [130.8, -12.4], [129.4, -14.9],
    [127.8, -14.1], [125.8, -14.4], [124, -16.4], [122.2, -17.9], [121, -19.5], [118.8, -20.3], [116.7, -20.6]],
  [[144.6, -40.7], [148.3, -40.9], [148.2, -42.5], [146.9, -43.6], [145.3, -42.2]],
  [[172.7, -34.4], [174.5, -36], [175.9, -37.5], [178.5, -37.7], [177, -39.3], [176, -41.3], [174.7, -41.3], [175.2, -40], [173.8, -39.2], [174.6, -37.5]],
  [[172.7, -40.5], [174.3, -41.4], [173.4, -43], [171.2, -44.5], [169.3, -46.6], [166.5, -46], [166.8, -45], [168.5, -43.8], [170.6, -42.7]],
];
const WM = { W: 1000, N: 82, S: -58, STEP: 2 };
WM.H = Math.round(WM.W * (WM.N - WM.S) / 360);
const wmX = lon => (lon + 180) / 360 * WM.W;
const wmY = lat => (WM.N - lat) / (WM.N - WM.S) * WM.H;

function wmInside(poly, x, y) {
  let ins = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ins = !ins;
  }
  return ins;
}
/* Landpunkte einmal berechnen (ein Pfad aus Strichen der Länge 0 mit runden Enden = sehr viele Punkte, kaum DOM) */
function wmDots() {
  if (wmDots.d) return wmDots.d;
  const boxes = WM_LAND.map(p => [Math.min(...p.map(q => q[0])), Math.max(...p.map(q => q[0])), Math.min(...p.map(q => q[1])), Math.max(...p.map(q => q[1]))]);
  const parts = [];
  for (let lat = WM.N - 1; lat > WM.S; lat -= WM.STEP) {
    for (let lon = -179; lon < 180; lon += WM.STEP) {
      if (WM_LAND.some((p, i) => lon >= boxes[i][0] && lon <= boxes[i][1] && lat >= boxes[i][2] && lat <= boxes[i][3] && wmInside(p, lon, lat)))
        parts.push(`M${wmX(lon).toFixed(1)} ${wmY(lat).toFixed(1)}h0`);
    }
  }
  return (wmDots.d = parts.join(''));
}

const WM_KIND = { vpn: 'VPN-Teilnehmer', traffic: 'Gegenstellen im Internet', access: 'Zugriffe auf díktyo' };
const WM_WHAT = { mcp: 'MCP (KI-Assistent)', api: 'API-Token', web: 'Browser-Sitzung', login: 'Anmeldung', login_fail: 'Fehlgeschlagene Anmeldung' };
const wmFlag = cc => /^[A-Z]{2}$/.test(cc || '') && cc !== 'EU' ? String.fromCodePoint(...[...cc].map(c => 0x1F1A5 + c.charCodeAt(0))) : '🌐';
function wmCountry(cc) {
  if (!cc) return t('unbekannt');
  try { return new Intl.DisplayNames([LANG], { type: 'region' }).of(cc) || cc; } catch { return cc; }
}
function wmAgo(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 120 ? t('gerade eben') : s < 7200 ? t('vor {n} min', { n: Math.round(s / 60) }) : s < 172800 ? t('vor {n} h', { n: Math.round(s / 3600) }) : t('vor {n} Tagen', { n: Math.round(s / 86400) });
}

function wmGroups(points, on) {
  const g = new Map();
  for (const p of points) {
    if (!on[p.kind]) continue;
    const k = `${p.kind}|${Math.round(p.lat)}|${Math.round(p.lon)}`;
    if (!g.has(k)) g.set(k, { kind: p.kind, lat: p.lat, lon: p.lon, cc: p.cc, city: p.city, items: [], bad: 0, approx: true });
    const x = g.get(k);
    x.items.push(p);
    if (p.kind === 'access' && (p.what === 'login_fail' || p.fails)) x.bad++;
    if (!p.approx) x.approx = false;
    if (!x.city && p.city) x.city = p.city;
  }
  return [...g.values()];
}

function wmArc(a, b) {
  const x0 = wmX(a.lon), y0 = wmY(a.lat), x1 = wmX(b.lon), y1 = wmY(b.lat);
  const dx = x1 - x0, dy = y1 - y0, d = Math.hypot(dx, dy) || 1;
  let nx = -dy / d, ny = dx / d;
  if (ny > 0) { nx = -nx; ny = -ny; }  // Bogen nach oben wölben
  const k = Math.min(140, d * .28);
  return `M${x0.toFixed(1)} ${y0.toFixed(1)}Q${((x0 + x1) / 2 + nx * k).toFixed(1)} ${((y0 + y1) / 2 + ny * k).toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`;
}

const WM_LIVE = 20;  // so viele Orte (die mit den meisten Einträgen) bekommen bewegte Pakete und Puls – schont CPU/GPU
const wmAnimOn = () => { try { return localStorage.getItem('dk_wm_anim') !== '0'; } catch { return true; } };

function wmSvg(data, on, sel, anim = true) {
  const motion = anim && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  const groups = wmGroups(data.points, on);
  const live = new Set([...groups.keys()].sort((a, b) => groups[b].items.length - groups[a].items.length || +groups[b].bad - +groups[a].bad).slice(0, WM_LIVE));
  const home = data.home;
  const arcs = home ? groups.map((g, i) => [g, i]).filter(([g]) => Math.hypot(wmX(g.lon) - wmX(home.lon), wmY(g.lat) - wmY(home.lat)) > 6).map(([g, i]) => {
    const toHome = g.kind !== 'traffic' || g.items.every(p => p.dir === 'in');  // Zugriffe, VPN und Verbindungen von außen kommen herein
    const d = toHome ? wmArc(g, home) : wmArc(home, g);
    const go = motion && live.has(i);
    const dur = (5 + (i % 5) * .8).toFixed(2);  // ruhig: 5–8 s je Bogen
    return `<path class="wm-arc ${g.kind}${g.bad ? ' bad' : ''}${go ? ' live' : ''}" d="${d}"/>${go ? `<circle class="wm-pkt ${g.kind}${g.bad ? ' bad' : ''}" r="2.4"><animateMotion dur="${dur}s" repeatCount="indefinite" path="${d}" begin="-${(i * .91 % 5).toFixed(2)}s"/></circle>` : ''}`;
  }).join('') : '';
  const boxes = home ? [[wmX(home.lon) - 10, wmY(home.lat) - 20, wmX(home.lon) + 70, wmY(home.lat) + 10]] : [];
  const labelOf = new Map();
  for (const g of [...groups].sort((a, b) => b.items.length - a.items.length)) {
    if (labelOf.size >= 10) break;
    const txt = `${g.city || wmCountry(g.cc)}${g.items.length > 1 ? ` · ${g.items.length}` : ''}`;
    const x = wmX(g.lon), y = wmY(g.lat), w = txt.length * 6 + 4;
    // derselbe Ort mit anderer Art (z. B. VPN und Zugriff aus Palma): nur einmal beschriften
    if ([...labelOf.keys()].some(o => (o.city || o.cc) === (g.city || g.cc) && Math.hypot(wmX(o.lon) - x, wmY(o.lat) - y) < 30)) continue;
    const cand = [[x + 10, y + 4, 'start'], [x - 10, y + 4, 'end'], [x + 10, y + 16, 'start'], [x - 10, y - 8, 'end']];
    for (const [lx, ly, anc] of cand) {
      const b = anc === 'start' ? [lx, ly - 10, lx + w, ly + 3] : [lx - w, ly - 10, lx, ly + 3];
      if (b[0] < 0 || b[2] > WM.W || boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1])) continue;
      boxes.push(b); labelOf.set(g, [lx, ly, anc, txt]); break;
    }
  }
  const pts = groups.map((g, i) => {
    const x = wmX(g.lon), y = wmY(g.lat), r = 3.2 + Math.min(6, Math.sqrt(g.items.length) * 1.4);
    const tip = `${wmCountry(g.cc)}${g.city ? ' · ' + g.city : ''} – ${t(WM_KIND[g.kind])}: ${g.items.slice(0, 6).map(p => p.service || p.label).join(', ')}${g.items.length > 6 ? ' …' : ''}`;
    return `<g class="wm-pt ${g.kind}${g.bad ? ' bad' : ''}${sel === i ? ' sel' : ''}" data-g="${i}" tabindex="0" role="button" aria-label="${h(tip)}">
      <title>${h(tip)}</title>${motion && live.has(i) ? `<circle class="wm-pulse" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" style="animation-delay:-${(i * .53 % 4.2).toFixed(2)}s"/>` : ''}
      <circle class="wm-core" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}"${g.approx ? ' stroke-dasharray="2 2"' : ''}/>
      ${labelOf.has(g) ? `<text x="${labelOf.get(g)[0].toFixed(1)}" y="${labelOf.get(g)[1].toFixed(1)}" text-anchor="${labelOf.get(g)[2]}" class="wm-lab">${h(labelOf.get(g)[3])}</text>` : ''}</g>`;
  }).join('');
  const hm = home ? `<g class="wm-home"><circle cx="${wmX(home.lon).toFixed(1)}" cy="${wmY(home.lat).toFixed(1)}" r="9" class="wm-home-ring"/>
      <circle cx="${wmX(home.lon).toFixed(1)}" cy="${wmY(home.lat).toFixed(1)}" r="4.2" class="wm-home-core"/>
      <text x="${(wmX(home.lon) + 12).toFixed(1)}" y="${(wmY(home.lat) - 8).toFixed(1)}" class="wm-lab home">${t('Zuhause')}</text></g>` : '';
  // zwei Ebenen: die Punktkarte (tausende Punkte) steht still in einer eigenen Grafik und wird nicht bei jedem Bild neu gezeichnet
  return { groups, svg: `<div class="wm-stage${motion ? '' : ' still'}"><svg viewBox="0 0 ${WM.W} ${WM.H}" class="wm-svg wm-bg" aria-hidden="true">
    <defs><radialGradient id="wmglow" cx="50%" cy="45%" r="60%"><stop offset="0" stop-color="rgba(var(--acc-rgb),.10)"/><stop offset="1" stop-color="rgba(var(--acc-rgb),0)"/></radialGradient></defs>
    <rect width="${WM.W}" height="${WM.H}" fill="url(#wmglow)"/>
    <path class="wm-grat" d="M0 ${wmY(0).toFixed(1)}H${WM.W}M0 ${wmY(23.4).toFixed(1)}H${WM.W}M0 ${wmY(-23.4).toFixed(1)}H${WM.W}M0 ${wmY(66.5).toFixed(1)}H${WM.W}"/>
    <path class="wm-land" d="${wmDots()}"/></svg>
    <svg viewBox="0 0 ${WM.W} ${WM.H}" class="wm-svg wm-fg" role="img" aria-label="${t('Weltkarte der Verbindungen')}">${arcs}${pts}${hm}</svg></div>` };
}

function wmDetails(items) {
  if (!items.length) return `<p class="muted">${t('Punkt oder Land anklicken, um die Einträge zu sehen.')}</p>`;
  return `<div class="table-wrap"><table class="wm-tab"><thead><tr><th>${t('Art')}</th><th>${t('Name / Programm')}</th><th>${t('Netzbetreiber')}</th><th>${t('Ort')}</th><th>${t('Details')}</th></tr></thead><tbody>
    ${items.slice(0, 300).map(p => `<tr class="${p.what === 'login_fail' || p.fails ? 'wm-bad' : ''}"><td><span class="wm-dot ${p.kind}"></span>${h(t(WM_KIND[p.kind]))}</td>
      <td><b>${h(p.service && p.kind !== 'vpn' ? p.service : p.label)}</b>${p.kind === 'access' ? `<br><small class="muted">${h(t(WM_WHAT[p.what] || p.what))} · ${h(p.label)}</small>` : ''}${p.kind === 'traffic' && p.service && p.label !== p.service ? `<br><small class="muted">${h(p.label)}</small>` : ''}${p.kind === 'traffic' && (p.locals || []).length ? `<br><small class="muted">${p.dir === 'in' ? t('herein zu {d}', { d: h(p.locals.join(', ')) }) : t('von {d}', { d: h(p.locals.join(', ')) })}</small>` : ''}${p.dir === 'in' || p.dir === 'both' ? ` <span class="badge warn">${t('aus dem Internet herein')}</span>` : ''}</td>
      <td>${h(p.org || '–')}${p.ip ? `<br><small class="muted mono">${h(p.ip)}</small>` : ''}</td>
      <td>${wmFlag(p.cc)} ${h(wmCountry(p.cc))}${p.city ? `<br><small class="muted">${h(p.city)}</small>` : ''}${p.approx ? `<br><small class="muted">${p.how === 'relay' ? t('ungefähr (über Relay {r})', { r: h(p.relay) }) : t('ungefähr (Landesmitte)')}</small>` : ''}</td>
      <td>${p.kind === 'access' ? `${t('{n} Zugriffe', { n: p.hits })}${p.fails ? ` · <b class="errc">${t('{n} abgewiesen', { n: p.fails })}</b>` : ''}<br><small class="muted">${t('zuletzt {w}', { w: wmAgo(p.last) })}</small>`
        : p.kind === 'traffic' ? (() => { const [v, u] = splitBytes(p.bytes); return `${p.bytes ? `${v} ${u}` : ''}${p.conns ? `${p.bytes ? ' · ' : ''}${t('{n} Verbindungen', { n: p.conns })}` : ''}${(p.ports || []).length ? `<br><small class="muted mono">${h(p.ports.join(' '))}</small>` : ''}<br><small class="muted">${h(p.source)}</small>`; })()
        : `${p.online ? `<span class="okc">${t('online')}</span>` : `<span class="muted">${t('offline')}</span>`}${p.direct === true ? ` · ${t('direkt')}` : p.direct === false ? ` · ${t('über Relay')}` : ''}${p.os ? `<br><small class="muted">${h(p.os)}</small>` : ''}`}</td></tr>`).join('')}
    </tbody></table></div>${items.length > 300 ? `<p class="muted small">${t('{n} weitere', { n: items.length - 300 })}</p>` : ''}`;
}

async function tabWorldmap(ctx) {
  const P = `/api/profiles/${ctx.pid}`;
  const ui = tabWorldmap.ui[ctx.pid] || (tabWorldmap.ui[ctx.pid] = { on: { vpn: true, traffic: true, access: true }, sel: null, cc: '' });
  const data = await api('GET', `${P}/worldmap`);
  const geo = data.geo || {}, files = geo.files || {};
  const count = k => data.points.filter(p => p.kind === k).length;
  const countries = {};
  for (const p of data.points) {
    if (!ui.on[p.kind]) continue;
    const c = countries[p.cc || '?'] || (countries[p.cc || '?'] = { cc: p.cc, vpn: 0, traffic: 0, access: 0, bad: 0 });
    c[p.kind]++;
    if (p.kind === 'access' && (p.fails || p.what === 'login_fail')) c.bad++;
  }
  const clist = Object.values(countries).sort((a, b) => (b.vpn + b.traffic + b.access) - (a.vpn + a.traffic + a.access));
  const notes = [];
  if (!geo.available) notes.push(`<b>${t('Ohne GeoIP-Datei kennt díktyo nur ungefähre Orte')}</b> ${t('(Tailscale-Relay, Länderkürzel von ntopng bzw. Cloudflare). Eine Länderdatei ordnet jede öffentliche Adresse einem Land zu – sie bleibt auf deinem Server, abgefragt wird nichts im Internet.')}`
    + (data.admin ? ` <button class="sm" data-geo="country">${t('Länderdatei laden (DB-IP, ca. 8 MB)')}</button>` : ` ${t('Ein Administrator kann sie hier laden.')}`));
  else if (!files.asn && data.admin) notes.push(`${t('Optional: Mit der Netzbetreiber-Datei steht bei jeder Adresse, wem sie gehört (z. B. „Anthropic“, „Amazon“).')} <button class="sm" data-geo="asn">${t('Netzbetreiber-Datei laden (ca. 10 MB)')}</button>`);
  if (!data.sources.some(s => s.driver === 'overlay')) notes.push(t('VPN-Teilnehmer erscheinen, sobald eine VPN-Integration (Tailscale, Headscale, ZeroTier) eingerichtet ist.'));
  const traf = data.sources.filter(s => s.remote != null);
  if (!traf.length) notes.push(t('Wohin deine Geräte verbinden (z. B. Alexa zu Amazon, Fernseher zu Netflix), sieht díktyo nur mit einer Quelle für Verbindungen: bei der MikroTik- oder OPNsense-Integration „Verbindungen für die Weltkarte lesen“ einschalten oder ntopng einrichten.'));
  for (const s of traf.filter(s => s.error)) notes.push(`<b>${h(s.name)}:</b> ${h(tm(s.error))}`);
  if (traf.length && traf.every(s => s.remote === 0 && !s.error)) notes.push(t('Noch keine Gegenstellen – nach der nächsten Abfrage erscheinen sie hier (MikroTik/OPNsense lesen die Verbindungstabelle alle 5 Minuten; ntopng muss den Internetverkehr sehen).'));
  if (data.unplaced) notes.push(t('{n} Einträge ohne bekannten Ort (keine öffentliche Adresse bzw. kein Relay bekannt).', { n: data.unplaced }));
  const dbip = Object.values(files).some(f => f.dbip);

  // Animation anhalten, solange die Karte nicht zu sehen ist (anderer Browser-Tab, weggescrollt)
  let seen = true;
  const pause = () => {
    const st = $('.wm-stage', ctx.el), fg = $('.wm-fg', ctx.el);
    if (!st || !fg) return;
    const halt = !seen || document.hidden;
    st.classList.toggle('paused', halt);
    try { if (halt) fg.pauseAnimations(); else fg.unpauseAnimations(); } catch { }
  };
  if (tabWorldmap.io) tabWorldmap.io.disconnect();
  if (tabWorldmap.vis) document.removeEventListener('visibilitychange', tabWorldmap.vis);
  tabWorldmap.vis = pause;
  document.addEventListener('visibilitychange', pause);

  const draw = () => {
    const { groups, svg } = wmSvg(data, ui.on, ui.sel, wmAnimOn());
    $('#wm-map', ctx.el).innerHTML = svg;
    pause();
    const det = ui.sel != null && groups[ui.sel] ? groups[ui.sel].items : ui.cc ? data.points.filter(p => ui.on[p.kind] && (p.cc || '?') === ui.cc) : [];
    $('#wm-det', ctx.el).innerHTML = `<h3>${ui.sel != null && groups[ui.sel] ? `${wmFlag(groups[ui.sel].cc)} ${h(wmCountry(groups[ui.sel].cc))}${groups[ui.sel].city ? ' · ' + h(groups[ui.sel].city) : ''}` : ui.cc ? `${wmFlag(ui.cc)} ${h(wmCountry(ui.cc === '?' ? '' : ui.cc))}` : t('Einträge')}</h3>${wmDetails(det)}`;
    const wrap = $('#wm-map', ctx.el);
    if (data.home && wrap.scrollWidth > wrap.clientWidth + 4 && !wrap.dataset.scrolled) {  // Handy: Karte seitlich wischen, zu Hause in der Mitte
      wrap.dataset.scrolled = 1;
      wrap.scrollLeft = wmX(data.home.lon) / WM.W * wrap.scrollWidth - wrap.clientWidth / 2;
    }
    $$('.wm-pt', ctx.el).forEach(el => {
      const pick = () => { ui.sel = +el.dataset.g === ui.sel ? null : +el.dataset.g; ui.cc = ''; draw(); };
      el.onclick = pick;
      el.onkeydown = ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } };
    });
  };

  ctx.el.innerHTML = `<div class="panel wm-panel">
    <div class="row between wm-head"><h3>${t('Weltkarte der Verbindungen')}</h3>
      <div class="row wm-legend">${Object.keys(WM_KIND).filter(k => k !== 'access' || data.admin).map(k => `<label class="wm-chip ${k}"><input type="checkbox" data-k="${k}" ${ui.on[k] ? 'checked' : ''}><span class="wm-dot ${k}"></span>${t(WM_KIND[k])} <b>${count(k)}</b></label>`).join('')}<label class="wm-chip anim" title="${h(t('Bewegte Bögen und Pulse – aus spart Rechenleistung'))}"><input type="checkbox" data-anim ${wmAnimOn() ? 'checked' : ''}>${t('Animation')}</label></div></div>
    <div class="wm-wrap" id="wm-map"></div>
    <div class="row wm-foot"><span class="muted small">${data.home ? `${t('Zuhause')}: ${wmFlag(data.home.cc)} ${h(wmCountry(data.home.cc))}${data.home.city ? ' · ' + h(data.home.city) : ''} (${data.home.src === 'manual' ? t('von Hand gewählt') : t('aus der Internet-Adresse des Routers')})` : t('Eigener Standort unbekannt – Land wählen, dann zeigen Bögen, woher Verbindungen kommen.')}</span>
      ${ctx.canEdit ? `<select id="wm-home" style="width:auto"><option value="">${t('Standort: automatisch')}</option>${Object.keys(WM_CC).map(cc => [cc, wmCountry(cc)]).sort((a, b) => a[1].localeCompare(b[1])).map(([cc, n]) => `<option value="${cc}" ${data.home?.src === 'manual' && data.home.cc === cc ? 'selected' : ''}>${h(n)}</option>`).join('')}</select>` : ''}
      <span class="grow"></span><span class="muted small">${t('gestrichelter Rand = Ort nur ungefähr bekannt')}</span></div>
    ${notes.length ? `<div class="wv-info">${notes.map(n => `<p>${n}</p>`).join('')}</div>` : ''}
    ${dbip ? `<p class="muted small" style="margin:6px 0 0">${t('IP-Geolokation')}: <a href="https://db-ip.com" target="_blank" rel="noopener">IP Geolocation by DB-IP</a> (CC BY 4.0)</p>` : ''}
  </div>
  <div class="grid2 wm-grid">
    <div class="panel"><h3>${t('Länder')}</h3>${clist.length ? `<div class="table-wrap"><table class="wm-tab"><thead><tr><th>${t('Land')}</th>${Object.keys(WM_KIND).filter(k => k !== 'access' || data.admin).map(k => `<th class="num"><span class="wm-dot ${k}" title="${h(t(WM_KIND[k]))}"></span></th>`).join('')}</tr></thead><tbody>
      ${clist.map(c => `<tr class="wm-crow${ui.cc === (c.cc || '?') ? ' on' : ''}" data-cc="${h(c.cc || '?')}"><td>${wmFlag(c.cc)} ${h(wmCountry(c.cc))}${c.bad ? ` <span class="badge risk">${t('{n} abgewiesen', { n: c.bad })}</span>` : ''}</td>${Object.keys(WM_KIND).filter(k => k !== 'access' || data.admin).map(k => `<td class="num">${c[k] || ''}</td>`).join('')}</tr>`).join('')}
      </tbody></table></div>` : `<p class="muted">${t('Noch keine Verbindungen mit bekanntem Ort.')}</p>`}</div>
    <div class="panel" id="wm-det"></div>
  </div>
  ${data.admin ? `<div class="panel wm-acc"><h3>${t('Zugriffe auf díktyo')}</h3>
    <p class="muted" style="margin-top:0">${t('díktyo zählt je Absender-Adresse und Programm, wie oft es angesprochen wurde (MCP, API-Token, Browser, Anmeldungen) – ohne Pfade und Inhalte, 30 Tage lang. Nur Administratoren sehen das.')}</p>
    ${data.access_off ? `<p class="warnc">${t('Die Zählung ist ausgeschaltet.')}</p>` : `<p>${t('Aus dem eigenen Netz: {s} Absender, {n} Zugriffe. Aus dem Internet: {i} Absender.', { s: data.access_local?.sources || 0, n: data.access_local?.hits || 0, i: count('access') })}</p>`}
    <p class="muted small">${t('Hinweis: Claude Code oder Claude Desktop auf deinem Rechner fragen díktyo aus deinem Netz an – das zählt als „eigenes Netz“. Aus den USA kommen nur Anfragen, wenn ein Dienst im Internet díktyo direkt aufruft (z. B. ein Connector in claude.ai über einen Tunnel). Steht díktyo hinter einem Proxy oder Tunnel, wertet díktyo X-Forwarded-For bzw. CF-Connecting-IP aus.')}</p>
    <div class="row"><button class="sm" data-acc="${data.access_off ? 'on' : 'off'}">${data.access_off ? t('Zählung einschalten') : t('Zählung ausschalten')}</button>${data.access_off ? '' : `<button class="sm danger" data-acc="clear">${t('Liste leeren')}</button>`}</div></div>` : ''}`;
  draw();
  if ('IntersectionObserver' in window) {
    tabWorldmap.io = new IntersectionObserver(es => { seen = es.some(e => e.isIntersecting); pause(); });
    tabWorldmap.io.observe($('#wm-map', ctx.el));
  }
  const an = $('[data-anim]', ctx.el);
  if (an) an.onchange = () => { try { localStorage.setItem('dk_wm_anim', an.checked ? '1' : '0'); } catch { } draw(); };
  $$('[data-k]', ctx.el).forEach(c => c.onchange = () => { ui.on[c.dataset.k] = c.checked; ui.sel = null; ctx.reload(); });
  $$('.wm-crow', ctx.el).forEach(r => r.onclick = () => { ui.cc = ui.cc === r.dataset.cc ? '' : r.dataset.cc; ui.sel = null; $$('.wm-crow', ctx.el).forEach(x => x.classList.toggle('on', x.dataset.cc === ui.cc)); draw(); });
  const hs = $('#wm-home', ctx.el);
  if (hs) hs.onchange = async () => { try { await api('PUT', `${P}/worldmap/home`, { cc: hs.value }); ctx.reload(); } catch (e) { toast(e.message, true); } };
  $$('[data-geo]', ctx.el).forEach(b => b.onclick = async () => {
    b.disabled = true; b.textContent = t('wird geladen …');
    try { await api('POST', '/api/geoip/download', { kind: b.dataset.geo }); toast(t('GeoIP-Datei geladen')); ctx.reload(); } catch (e) { toast(e.message, true); b.disabled = false; }
  });
  $$('[data-acc]', ctx.el).forEach(b => b.onclick = async () => {
    const a = b.dataset.acc;
    if (a === 'clear' && !await confirmDlg(t('Liste leeren'), t('Alle gezählten Zugriffe löschen?'), t('Löschen'))) return;
    try { await api('PUT', '/api/accesslog', a === 'clear' ? { off: false, clear: true } : { off: a === 'off' }); ctx.reload(); } catch (e) { toast(e.message, true); }
  });
}
tabWorldmap.ui = {};
/* Länder für die Standortwahl (Kürzel wie in app/geoip.py CENTROIDS) */
const WM_CC = Object.fromEntries(('AD AE AF AG AL AM AO AR AT AU AZ BA BB BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN CO CR CU CV CY CZ DE DJ DK DM DO DZ '
  + 'EC EE EG ER ES ET FI FJ FO FR GA GB GD GE GH GI GL GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IM IN IQ IR IS IT JE JM JO JP KE KG KH KM KN KP KR KW KZ LA LB LC LI '
  + 'LK LR LS LT LU LV LY MA MC MD ME MG MK ML MM MN MO MR MT MU MV MW MX MY MZ NA NE NG NI NL NO NP NZ OM PA PE PG PH PK PL PR PS PT PY QA RO RS RU RW SA SB SC SD SE SG '
  + 'SI SK SL SM SN SO SR SS SV SY SZ TD TG TH TJ TL TM TN TO TR TT TW TZ UA UG US UY UZ VA VC VE VN VU WS XK YE ZA ZM ZW').split(' ').map(c => [c, 1]));
window.INV.weltkarte = tabWorldmap;
