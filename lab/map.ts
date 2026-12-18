import { Map as Maps, Path, RNG } from "rot-js";
import { Resvg } from "@resvg/resvg-js";
import { writeFileSync, mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
const icons = createRequire(import.meta.url)(
  "@iconify-json/pixelarticons/icons.json",
);
function render(body: string, width: number, height: number) {
  return new Resvg(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" shape-rendering="crispEdges">${body}</svg>`,
  )
    .render()
    .asPng();
}
export function makeMap(folder: string, seed = 42) {
  mkdirSync(folder, { recursive: true });
  const width = 25,
    height = 15,
    size = 24,
    data = Array<number>(width * height);
  const old = RNG.getState();
  try {
    RNG.setSeed(seed);
    new Maps.EllerMaze(width, height).create((x, y, wall) => {
      data[y * width + x] = wall ? 2 : 1;
    });
  } finally {
    RNG.setState(old);
  }
  const path: number[] = [];
  new Path.AStar(
    width - 2,
    height - 2,
    (x, y) =>
      x >= 0 && y >= 0 && x < width && y < height && data[y * width + x] === 1,
    { topology: 4 },
  ).compute(1, 1, (x, y) => path.push(y * width + x));
  if (path.length < 2) throw Error("No route");
  data[path[0]] = 3;
  data[path.at(-1)!] = 4;
  const tiles = ["", "tree-pine", "castle", "flag"].map(
    (name, i) =>
      `<rect width="24" height="24" fill="${i === 1 ? "#122a30" : "#304c4a"}"/>` +
      (name
        ? icons.icons[name].body.replaceAll(
            "currentColor",
            ["", "#3d826b", "#ffcb73", "#ff8466"][i],
          )
        : ""),
  );
  const at = (body: string, x: number, y: number) =>
    `<g transform="translate(${x * size} ${y * size})">${body}</g>`;
  writeFileSync(
    join(folder, "tiles.png"),
    render(tiles.map((t, i) => at(t, i, 0)).join(""), 96, 24),
  );
  const file = join(folder, "map.tmj");
  writeFileSync(
    file,
    JSON.stringify({
      type: "map",
      version: "1.10",
      width,
      height,
      tilewidth: size,
      tileheight: size,
      orientation: "orthogonal",
      renderorder: "right-down",
      infinite: false,
      nextlayerid: 2,
      nextobjectid: 1,
      layers: [
        {
          type: "tilelayer",
          name: "Forest",
          id: 1,
          x: 0,
          y: 0,
          width,
          height,
          visible: true,
          opacity: 1,
          data,
        },
      ],
      tilesets: [
        {
          firstgid: 1,
          name: "Forest",
          tilecount: 4,
          columns: 4,
          tilewidth: size,
          tileheight: size,
          image: "tiles.png",
          imagewidth: 96,
          imageheight: 24,
          margin: 0,
          spacing: 0,
        },
      ],
    }),
  );
  const loaded: number[] = JSON.parse(readFileSync(file, "utf8")).layers[0]
    .data;
  const body = loaded
    .map((id, i) =>
      at(
        tiles[id - 1] +
          (id === 1 && path.includes(i)
            ? '<rect x="10" y="10" width="4" height="4" fill="#ffcb73"/>'
            : ""),
        i % width,
        Math.floor(i / width),
      ),
    )
    .join("");
  writeFileSync(
    join(folder, "route.png"),
    render(body, width * size, height * size),
  );
  return {
    seed,
    steps: path.length - 1,
    icons: Object.keys(icons.icons).length,
  };
}
