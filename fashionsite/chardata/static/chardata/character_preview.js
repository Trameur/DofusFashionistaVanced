/* Character preview: stacks baked skin parts on a canvas using the pose the
   server sends. Drag to turn, idle animation loops. */
(function (global) {
    'use strict';

    var TURN = ['0', '1', '2', '3', '4', '5', '6', '7'];
    // mirror(d) = (4 - d) mod 8; the client ships five orientations.
    var MIRROR_OF = { '3': '1', '4': '0', '7': '5' };
    var PAD = 2;
    // Where the feet stand, as a share of the canvas height, and the least empty border.
    var GROUND = 0.88;
    var BORDER = 0.02;
    // A colour channel at which the game leaves the drawing as it is.
    var NEUTRAL = 127;
    var WHITE = [NEUTRAL, NEUTRAL, NEUTRAL];

    // A place is a matrix, then what the row does to the colours, if anything.
    function mirroredPlace(m) {
        return [-m[0], -m[1], -m[2]].concat(m.slice(3));
    }

    function mirrored(frame) {
        return frame.map(function (r) {
            var out = {};
            for (var key in r) { out[key] = r[key]; }
            out.m = mirroredPlace(r.m);
            return out;
        });
    }

    function fillMirrors(orientations, mirror) {
        for (var target in MIRROR_OF) {
            var from = orientations[MIRROR_OF[target]];
            if (from && !orientations[target]) {
                orientations[target] = mirror(from);
            }
        }
    }

    // a then b, both [rx, ux, tx, ry, uy, ty].
    function compose(a, b) {
        return [a[0] * b[0] + a[1] * b[3],
                a[0] * b[1] + a[1] * b[4],
                a[0] * b[2] + a[1] * b[5] + a[2],
                a[3] * b[0] + a[4] * b[3],
                a[3] * b[1] + a[4] * b[4],
                a[3] * b[2] + a[4] * b[5] + a[5]].concat((a.length > 6 ? a : b).slice(6));
    }

    // Three factors and four additions, over the colour the piece takes.
    function recoloured(rgb, change) {
        return rgb.map(function (value, i) { return value * change[i] / NEUTRAL; })
            .concat(change.slice(3));
    }

    function scaledBy(k, m) {
        return [k * m[0], k * m[1], k * m[2], k * m[3], k * m[4], k * m[5]].concat(m.slice(6));
    }

    function ownNumber(id) {
        var found = /^dofus2-(\d+)$/.exec(id);
        return found ? found[1] : null;
    }

    function mountColors(mount) {
        var out = {};
        var list = (mount && mount.colors) || [];
        for (var i = 0; i < list.length; i++) {
            out[i + 1] = [parseInt(list[i].substr(0, 2), 16),
                          parseInt(list[i].substr(2, 2), 16),
                          parseInt(list[i].substr(4, 2), 16)];
        }
        return out;
    }

    function CharacterPreview(canvas, options) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.base = options.assetBase.replace(/\/$/, '');
        // Pieces are id-addressed and cached a year; only the url can bust it.
        this.stamp = options.assetVersion
            ? '?v=' + encodeURIComponent(options.assetVersion) : '';
        // The cache file names carry the format version.
        this.formats = options.assetFormats || {};
        this.look = options.look;
        this.colors = options.colors || {};
        var cssWidth = canvas.clientWidth || canvas.width / 2;
        var cssHeight = canvas.clientHeight || canvas.height / 2;
        var ratio = Math.min(Math.max(window.devicePixelRatio || 1, 2), 3);
        canvas.width = Math.round(cssWidth * ratio);
        canvas.height = Math.round(cssHeight * ratio);
        this.origin = options.origin || [canvas.width / 2, canvas.height * GROUND];
        this.framed = !!options.origin;
        this.baseScale = (options.scale || 1) * ratio / 2;
        this.scale = this.baseScale * (this.look.scale || 1);
        this.orientation = options.orientation || '1';
        this.order = TURN;
        this.frame = 0;
        this.images = {};
        this.manifests = {};
        this.poses = null;
        this.mount = null;
        this.mountColors = mountColors(this.look.mount);
        this.tints = {};
        this.skins = this.skinList();
        // Dofus 2 has parts for one class and places for one head, by skin number.
        this.worn = this.look.fits ? this.skins.map(ownNumber) : [];
        this.fits = null;
    }

    CharacterPreview.prototype.suffix = function (kind) {
        var n = this.formats[kind];
        return n ? '-v' + n : '';
    };

    CharacterPreview.prototype.skinList = function () {
        var ids = [this.look.stance, this.look.body, this.look.head];
        for (var node in this.look.gear) {
            ids.push(this.look.gear[node]);
        }
        return ids.filter(function (id) { return !!id; });
    };

    CharacterPreview.prototype.load = function () {
        var self = this;
        var jobs = [fetch(this.base + '/poses/' + this.look.bones
                + this.suffix('pose') + '.json' + this.stamp)
            .then(function (r) { return r.json(); })
            .then(function (data) {
                fillMirrors(data.orientations, function (pose) {
                    return {nodes: pose.nodes, frames: pose.frames,
                            places: pose.places.map(mirroredPlace)};
                });
                self.poses = data;
                self.order = TURN.filter(function (d) { return data.orientations[d]; });
            })];
        if (this.look.mount) {
            jobs.push(fetch(this.base + '/mount/' + this.look.mount.bone
                    + '/parts' + this.suffix('mount') + '.json' + this.stamp)
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) {
                    if (!data) { return; }
                    fillMirrors(data.orientations, mirrored);
                    self.mount = data;
                })
                .catch(function () {}));
        }
        this.skins.forEach(function (id) {
            jobs.push(fetch(self.base + '/parts/' + id + '/parts'
                    + self.suffix('skin') + '.json' + self.stamp)
                .then(function (r) { return r.ok ? r.json() : null; })
                .then(function (data) {
                    if (!data) { return; }
                    self.manifests[id] = data;
                    return self.decoded(id);
                })
                .catch(function () {}));
        });
        return Promise.all(jobs).then(function () {
            if (!self.poses || !self.manifests[self.look.body]
                    || !self.image(self.look.body).naturalWidth) {
                throw new Error('no character art');
            }
            if (self.look.mount && !self.mount) {
                throw new Error('no mount art');
            }
            return self;
        });
    };

    CharacterPreview.prototype.image = function (skinId) {
        if (!this.images[skinId]) {
            var img = new Image();
            img.src = this.base + '/parts/' + skinId + '/atlas.webp' + this.stamp;
            this.images[skinId] = img;
        }
        return this.images[skinId];
    };

    // How Dofus 2 places each part on the last of these skins it knows, else on anyone.
    CharacterPreview.prototype.placed = function () {
        var rows = {}, out = {}, self = this;
        this.skins.forEach(function (id) {
            var fits = self.worn.length && (self.manifests[id] || {}).fits;
            for (var part in fits || {}) {
                rows[part] = Object.assign(rows[part] || {}, fits[part]);
            }
        });
        for (var part in rows) {
            var skin = this.worn.concat().reverse().concat('0').filter(function (number) {
                return number && rows[part][number];
            })[0];
            if (!skin || !this.held(part)) { continue; }
            var row = rows[part][skin];
            out[part] = {part: part, node: row[6] || part, m: row.slice(0, 6)};
            out[out[part].node] = out[part];
        }
        return out;
    };

    CharacterPreview.prototype.held = function (part) {
        for (var i = this.skins.length - 1; i >= 0; i--) {
            var manifest = this.manifests[this.skins[i]];
            if (manifest && manifest[part]) {
                return {skin: this.skins[i], layers: [].concat(manifest[part])};
            }
        }
        return null;
    };

    // The last skin that has a node draws it, with nothing when it empties it.
    CharacterPreview.prototype.drawingOf = function (node) {
        if ((this.look.covered || []).indexOf(node) >= 0) { return {layers: []}; }
        this.fits = this.fits || this.placed();
        var names = [node];
        for (var i = 0; i < this.worn.length; i++) {
            if (this.worn[i]) { names.unshift(node.replace('_', '_' + this.worn[i] + '_')); }
        }
        for (i = 0; i < names.length; i++) {
            var fit = this.fits[names[i]];
            var drawing = fit && fit.node !== names[i] ? null : this.held(fit ? fit.part : names[i]);
            if (drawing) {
                drawing.m = fit && fit.m;
                return drawing;
            }
        }
        return null;
    };

    CharacterPreview.prototype.tinted = function (img, rgb, sx, sy, w, h) {
        var key = [img.src, sx, sy, rgb].join(' ');
        if (this.tints[key]) { return this.tints[key]; }
        var c = this.tints[key] = document.createElement('canvas');
        var ctx = c.getContext('2d', {willReadFrequently: true});
        c.width = w;
        c.height = h;
        ctx.drawImage(img, sx, sy, w, h, 0, 0, w, h);
        var picture = ctx.getImageData(0, 0, w, h);
        for (var i = 0; i < picture.data.length; i += 1) {
            picture.data[i] = (i % 4 < 3 ? picture.data[i] * rgb[i % 4] / NEUTRAL : picture.data[i])
                + (rgb[3 + i % 4] || 0) * 255 / NEUTRAL;
        }
        ctx.putImageData(picture, 0, 0);
        return c;
    };

    CharacterPreview.prototype.decoded = function (skinId) {
        var img = this.image(skinId);
        if (img.complete && img.naturalWidth) { return null; }
        return img.decode ? img.decode().catch(function () {})
            : new Promise(function (done) {
                img.onload = img.onerror = function () { done(); };
            });
    };

    CharacterPreview.prototype.mountImage = function (part) {
        var bone = this.look.mount.bone;
        var key = 'mount/' + bone + '/' + part;
        if (!this.images[key]) {
            var img = new Image();
            img.src = this.base + '/mount/' + bone + '/' + part + '.png' + this.stamp;
            this.images[key] = img;
        }
        return this.images[key];
    };

    // One size for every direction and moment: the asked one, or less when a hat, wings or
    // a mount would leave the canvas.
    CharacterPreview.prototype.enframe = function () {
        this.framed = true;
        var shown = [this.orientation, this.frame, this.baseScale, this.origin];
        var reach = this.reach = {side: 0, up: 0, down: 0};
        this.origin = [0, 0];
        this.baseScale = 1;
        this.scale = this.look.scale || 1;
        for (var direction in this.poses.orientations) {
            if (MIRROR_OF[direction]) { continue; }
            this.orientation = direction;
            var length = this.poses.orientations[direction].frames.length;
            for (this.frame = 0; this.frame < length; this.frame++) { this.draw(); }
        }
        this.reach = null;
        this.orientation = shown[0];
        this.frame = shown[1];
        var width = this.canvas.width, height = this.canvas.height;
        var border = height * BORDER;
        this.baseScale = Math.min(shown[2], (width / 2 - border) / reach.side,
                                  (height - 2 * border) / (reach.up + reach.down));
        this.scale = this.baseScale * (this.look.scale || 1);
        this.origin = [shown[3][0], Math.max(border + reach.up * this.baseScale,
            Math.min(shown[3][1], height - border - reach.down * this.baseScale))];
    };

    CharacterPreview.prototype.measure = function (m, bounds, scale) {
        for (var i = 0; i < 4; i++) {
            var x = bounds.x + (i % 2 ? (bounds.w - 2 * PAD) / bounds.ppu : 0);
            var y = bounds.y - (i > 1 ? (bounds.h - 2 * PAD) / bounds.ppu : 0);
            var up = scale * (m[3] * x + m[4] * y + m[5]);
            this.reach.side = Math.max(this.reach.side, Math.abs(scale * (m[0] * x + m[1] * y + m[2])));
            this.reach.up = Math.max(this.reach.up, up);
            this.reach.down = Math.max(this.reach.down, -up);
        }
    };

    CharacterPreview.prototype.draw = function () {
        var ctx = this.ctx;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        if (!this.poses) { return; }
        if (!this.framed) { this.enframe(); }
        var pose = this.poses.orientations[this.orientation];
        if (!pose) { return; }
        var rows = this.mount && this.mount.orientations[this.orientation];
        if (rows) {
            this.drawMounted(pose, rows);
        } else {
            this.drawCharacter(pose, null, this.scale, 1);
        }
        ctx.setTransform(1, 0, 0, 1, 0, 0);
    };

    // Drawn in place of the slot, which puts the near leg in front.
    CharacterPreview.prototype.drawMounted = function (pose, rows) {
        var size = (this.look.mount.scale || 100) / 100;
        var scale = this.baseScale * size;
        var seated = false;
        for (var i = 0; i < rows.length; i++) {
            var row = rows[i];
            if (row.rider !== undefined) {
                if (row.rider === this.look.mount.slot && !seated) {
                    seated = true;
                    // The seat scales with the mount, the rider does not.
                    this.drawCharacter(pose, row.m, scale, (this.look.scale || 1) / size);
                }
                continue;
            }
            this.paint(row.m, this.mount.parts[row.part], this.mountImage(row.part),
                       row.slot ? this.mountColors[row.slot] : null, scale);
        }
        if (!seated) { this.drawCharacter(pose, null, this.scale, 1); }
    };

    // A node somebody draws takes the place of the ones listed under it.
    CharacterPreview.prototype.drawCharacter = function (pose, seat, scale, breed) {
        var frame = pose.frames[this.frame % pose.frames.length];
        for (var i = 0; i < frame.length; i += 2) {
            var node = pose.nodes[frame[i]], m = pose.places[frame[i + 1]];
            var drawing = this.drawingOf(node[0]);
            if (!drawing) { continue; }
            this.drawPart(seat ? compose(seat, scaledBy(breed, m)) : m, drawing, scale);
            i += 2 * node[1];
        }
    };

    CharacterPreview.prototype.drawPart = function (m, drawing, scale) {
        if (drawing.m) { m = compose(m, drawing.m); }
        for (var i = 0; i < drawing.layers.length; i++) {
            var layer = drawing.layers[i];
            if (!layer.node) {
                this.paint(m, layer, this.image(drawing.skin),
                           layer.slot ? this.colors[layer.slot] : null, scale);
                continue;
            }
            var held = this.drawingOf(layer.node);
            if (held) { this.drawPart(compose(m, layer.m), held, scale); }
        }
    };

    CharacterPreview.prototype.paint = function (m, bounds, img, rgb, scale) {
        if (bounds && this.reach) { this.measure(m, bounds, scale); return; }
        if (!bounds || !img.complete || !img.naturalWidth) { return; }
        this.ctx.globalAlpha = m.length > 6 ? m[6] / NEUTRAL : 1;
        if (m.length > 7) { rgb = recoloured(rgb || WHITE, m.slice(7)); }
        var rx = m[0], ux = m[1], tx = m[2];
        var ry = m[3], uy = m[4], ty = m[5];
        var ppu = bounds.ppu;
        var ox = bounds.x - PAD / ppu;
        var oy = bounds.y + PAD / ppu;
        var s = scale;
        this.ctx.globalCompositeOperation = bounds.blend || 'source-over';
        this.ctx.imageSmoothingQuality = 'high';
        this.ctx.setTransform(
            s * rx / ppu, -s * ry / ppu, -s * ux / ppu, s * uy / ppu,
            s * (rx * ox + ux * oy + tx) + this.origin[0],
            -s * (ry * ox + uy * oy + ty) + this.origin[1]);
        // Skins come from one sheet and carry their spot on it; a mount piece
        // is still its own file and has none.
        var sx = bounds.sx || 0, sy = bounds.sy || 0;
        if (rgb) {
            this.ctx.drawImage(this.tinted(img, rgb, sx, sy, bounds.w, bounds.h), 0, 0);
        } else if (bounds.sx === undefined) {
            this.ctx.drawImage(img, 0, 0);
        } else {
            this.ctx.drawImage(img, sx, sy, bounds.w, bounds.h,
                               0, 0, bounds.w, bounds.h);
        }
    };

    CharacterPreview.prototype.start = function () {
        var self = this, last = 0;
        function tick(now) {
            if (self.poses && now - last > 1000 / self.poses.frameRate) {
                self.frame++;
                last = now;
            }
            self.draw();
            self.raf = requestAnimationFrame(tick);
        }
        this.draw();
        this.raf = requestAnimationFrame(tick);
        this.bindDrag();
        return this;
    };

    CharacterPreview.prototype.stop = function () {
        if (this.raf) { cancelAnimationFrame(this.raf); }
    };

    CharacterPreview.prototype.at = function (index) {
        var n = this.order.length;
        return this.order[((index % n) + n) % n];
    };

    CharacterPreview.prototype.turn = function (step) {
        this.orientation = this.at(this.order.indexOf(this.orientation) + step);
        this.frame = 0;
    };

    CharacterPreview.prototype.bindDrag = function () {
        var self = this, dragging = false, startX = 0, startIndex = 0;
        this.canvas.addEventListener('pointerdown', function (e) {
            dragging = true;
            startX = e.clientX;
            startIndex = self.order.indexOf(self.orientation);
            self.canvas.setPointerCapture(e.pointerId);
        });
        this.canvas.addEventListener('pointermove', function (e) {
            if (!dragging) { return; }
            var next = self.at(startIndex + Math.round((e.clientX - startX) / 40));
            if (next !== self.orientation) {
                self.orientation = next;
                self.frame = 0;
            }
        });
        this.canvas.addEventListener('pointerup', function () { dragging = false; });
        this.canvas.addEventListener('pointercancel', function () { dragging = false; });
    };

    global.CharacterPreview = CharacterPreview;
}(window));
