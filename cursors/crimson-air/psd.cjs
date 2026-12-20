const fs = require('fs'), path = require('path');
const psd = require(path.resolve(__dirname, '../../node_modules/ag-psd'));
psd.initializeCanvas(() => { throw Error('no canvas'); }, (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }));
const [file, dest] = process.argv.slice(2);
for (const { key, layers, merged } of JSON.parse(fs.readFileSync(file, 'utf8'))) {
  const pixels = s => ({ width: 64, height: 64, data: new Uint8ClampedArray(Buffer.from(s, 'base64')) });
  const children = layers.map(({ name, hidden, opacity, raw }) => ({ name, hidden, opacity, imageData: pixels(raw) }));
  const bytes = psd.writePsdBuffer({ width: 64, height: 64, imageData: pixels(merged), children }, { compress: true });
  const check = psd.readPsd(bytes, { useImageData: true });
  if (check.children.length !== children.length || check.children.some((item, i) => item.name !== children[i].name || !Buffer.from(item.imageData.data).equals(Buffer.from(children[i].imageData.data)))) throw Error(key);
  fs.writeFileSync(path.join(dest, key + '.psd'), bytes);
}
