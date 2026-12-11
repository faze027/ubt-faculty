"""Wood-texture composite facade panel v3, matched 1:1 to the thesis material photo (p25, Fig 16).
What the photo shows, and what this reproduces:
  * stack-bonded rectangular panels (joints aligned in both directions), ~480 mm wide x 960 mm tall
  * ONE sand/beige colour across all panels: board-to-board variation only a few percent
  * a deep pressed relief: wavy "cathedral" figure + coarse brushed grain, different in every panel
  * thin dark hairline joints
One 9.6 m x 4.8 m sheet = 20 x 5 = 100 unique panels (was a 2.4 m tile of 6 boards, which repeated
~12 times along a 30 m facade). Wraps seamlessly on both axes.
Outputs: out/tex_wood_panel.jpg (albedo), tex_wood_nor.jpg, tex_wood_rough.jpg, tex_wood_bump.jpg, preview."""
import numpy as np
from PIL import Image, ImageFilter

SW, SH = 9.6, 4.8                 # sheet size, m
NX, NY = 20, 5                    # panels across / up -> 0.48 x 0.96 m
W, H = 4096, 2048                 # px -> 2.34 mm / px
PW, PH = W // NX, H // NY         # px per panel (204 x 409)
rng = np.random.default_rng(16)

ph = np.asarray(Image.open('source/pages/img_p25_0.jpeg').convert('RGB')).astype(float)
lit = ph[20:440, 0:560].reshape(-1, 3)
lum = lit.mean(1)
sel = lit[(lum > np.percentile(lum, 45)) & (lum < np.percentile(lum, 95))]
base = np.median(sel, axis=0) * 1.30                       # photo mostly in shade: lift to sunlit tone
print('photo base colour (lit)', base.round())


def pnoise(shape, fy, fx, seed):
    """Periodic smooth noise via filtered random spectrum (wraps on both axes)."""
    r = np.random.default_rng(seed)
    F = np.fft.fft2(r.standard_normal(shape))
    ky = np.fft.fftfreq(shape[0])[:, None] * shape[0]
    kx = np.fft.fftfreq(shape[1])[None, :] * shape[1]
    F *= np.exp(-(ky / fy) ** 2 - (kx / fx) ** 2)
    n = np.real(np.fft.ifft2(F))
    return (n - n.mean()) / (n.std() + 1e-9)


alb = np.zeros((H, W, 3))
hgt = np.zeros((H, W))
rough = np.zeros((H, W))
weather = pnoise((H, W), 3, 6, 9)                          # very soft sheet-wide weathering, wraps
yy, xx = np.mgrid[0:PH, 0:PW].astype(float)
for j in range(NY):
    for i in range(NX):
        s = 1000 + j * NX + i
        r = np.random.default_rng(s)
        # --- figure: wavy arched ridges round a drifting centre line (pressed relief, as in the photo)
        drift = pnoise((PH, 1), 2, 1, s)[:, 0] * PW * 0.22 + PW * r.uniform(0.3, 0.7)
        d = np.abs(xx - drift[:, None])
        wob = pnoise((PH, PW), 3, 5, s + 1)
        phase = np.sqrt(d + 2) * r.uniform(0.28, 0.42) + yy / PH * r.uniform(1.5, 3.5) + wob * 0.45
        ridge = np.clip((np.cos(phase * 2 * np.pi) - 0.3) / 0.7, 0, 1) ** 1.3
        fig = np.clip(np.exp(-((d / (PW * r.uniform(0.35, 0.6))) ** 2)) + 0.2, 0, 1)
        brush = pnoise((PH, PW), 4, 120, s + 2)            # coarse brushed grain along the panel
        fine = pnoise((PH, PW), 1.5, 40, s + 3)
        pores = pnoise((PH, PW), 200, 200, s + 4)
        h = 0.6 * ridge * fig + 0.22 * brush + 0.10 * fine + 0.04 * pores
        # --- colour: one stock, +-3 % per panel, figure edges slightly darker (dirt in the relief)
        tone = r.normal(1.0, 0.03)
        warm = np.array([1.0, 1.0 + r.normal(0, 0.008), 1.0 + r.normal(0, 0.015)])
        t = 0.035 * brush + 0.025 * fine + 0.02 * pores
        c = (base / 255.0) * tone * warm * (1 + t[..., None]) * (1 - 0.14 * (ridge * fig)[..., None])
        # --- hairline joints: 2 px dark, 1 px soft each side (left + bottom edges; neighbours supply the rest)
        for (sl, k) in (((slice(None), slice(0, 2)), 0.28), ((slice(None), slice(2, 3)), 0.7),
                        ((slice(PH - 2, PH), slice(None)), 0.28), ((slice(PH - 3, PH - 2), slice(None)), 0.7)):
            c[sl] *= k
            h[sl] -= 1.0 if k < 0.5 else 0.4
        ys, xs = slice(j * PH, (j + 1) * PH), slice(i * PW, (i + 1) * PW)
        alb[ys, xs] = c
        hgt[ys, xs] = h
        rough[ys, xs] = 0.66 + 0.06 * fine - 0.06 * ridge * fig
alb *= (1 + 0.025 * weather)[..., None]
alb *= (base / 255.0) / alb.reshape(-1, 3).mean(0)          # keep the photo's average colour (L5 dE check)
img = np.clip(alb * 255, 0, 255).astype(np.uint8)
Image.fromarray(img).filter(ImageFilter.GaussianBlur(0.4)).save('out/tex_wood_panel.jpg', quality=90)
hs = np.asarray(Image.fromarray(((hgt - hgt.min()) / np.ptp(hgt) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(float) / 255
dx = (np.roll(hs, -1, 1) - np.roll(hs, 1, 1)) * 5.0
dy = (np.roll(hs, -1, 0) - np.roll(hs, 1, 0)) * 5.0
n = np.stack([-dx, dy, np.ones_like(dx)], -1)
n /= np.linalg.norm(n, axis=-1, keepdims=True)
Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)).save('out/tex_wood_nor.jpg', quality=92)
Image.fromarray((np.clip(rough, 0, 1) * 255).astype(np.uint8)).save('out/tex_wood_rough.jpg', quality=90)
Image.fromarray((hs * 255).astype(np.uint8)).save('out/tex_wood_bump.jpg', quality=90)
Image.fromarray(img).resize((1024, 512)).save('out/tex_wood_preview.png')
print('albedo mean', img.reshape(-1, 3).mean(0).round(), f'sheet {SW} x {SH} m, {NX * NY} unique panels {SW / NX:.2f} x {SH / NY:.2f} m')
