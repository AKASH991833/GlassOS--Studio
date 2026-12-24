"""Illustrative acrylic compositing for the dashboard (not a screen capture)."""
from functools import lru_cache
try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    Image = ImageDraw = ImageFilter = None

@lru_cache(maxsize=8)
def backdrop(width, height, material, tint, taskbar, blur, wallpaper=None):
    if Image is None:
        return None
    width=max(2,int(width));height=max(2,int(height))
    img=Image.new("RGB",(width,height),"#0C1732")
    d=ImageDraw.Draw(img)
    for y in range(height):
        t=y/max(1,height-1)
        d.line((0,y,width,y),fill=(round(11+24*t),round(25+3*t),round(57+40*t)))
    # Original abstract artwork, intentionally high contrast behind the glass.
    d.ellipse((-width*.60,-height*.18,width*.91,height*.92),fill="#216EA7")
    d.ellipse((-width*.47,-height*.12,width*.82,height*.70),fill="#69CBF2")
    d.ellipse((-width*.29,-height*.16,width*.62,height*.57),fill="#11375F")
    d.ellipse((width*.15,height*.38,width*1.46,height*1.28),fill="#613CA4")
    d.ellipse((width*.37,height*.50,width*1.34,height*1.35),fill="#C08DF0")
    d.ellipse((width*.40,height*.79,width*1.26,height*1.40),fill="#4A2B75")
    img=img.filter(ImageFilter.GaussianBlur(max(2,width*.025)))
    if wallpaper:
        from .wallpaper import sample
        from PIL import ImageOps
        source=sample(wallpaper)
        if source is not None:
            img=ImageOps.fit(source,(width,height))
    scene=img.copy()
    box=(12,32,width-12,height-51)
    if box[2]>box[0] and box[3]>box[1]:
        kind={"clear-blur":.10,"acrylic":.28,"mica":.78,"mica-alt":.86}[material]
        alpha=min(.96,kind+tint/255*.36)
        underlying=img.filter(ImageFilter.GaussianBlur(10 if material=="clear-blur" else 16)).crop(box)
        overlay=Image.new("RGB",underlying.size,"#10253D")
        scene.paste(Image.blend(underlying,overlay,alpha),box[:2])
    bar=(16,height-36,width-16,height-10)
    if taskbar!="clear" and bar[2]>bar[0]:
        underlying=img.filter(ImageFilter.GaussianBlur(max(0,blur))).crop(bar)
        overlay=Image.new("RGB",underlying.size,"#102338")
        scene.paste(Image.blend(underlying,overlay,.95 if taskbar=="normal" else .25+tint/255*.45),bar[:2])
    return scene
