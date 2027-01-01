#!/usr/bin/env python3
"""Original 5-minute moral story producer: Chotu and the Last Mango.

Workflow: locked-character storyboard -> per-line multi-voice TTS ->
Ken Burns animated frames -> burned dialogue captions -> synthesised
music/SFX bed -> loudnorm -14 LUFS -> 1920x1080 (+ vertical cut).
Base frames: AI-generated hero images in --frames-ai dir if present,
otherwise PIL illustrated gradient frames. All art/script original.
"""
import argparse, json, math, os, subprocess, sys, textwrap
from pathlib import Path

LOCK = {
 "Chotu": "Chotu: small cute brown sparrow with red scarf, big curious eyes, 3D cartoon style",
 "Dadi": "Dadi Kachua: old kind green turtle with round glasses and green shawl, 3D cartoon",
 "Lalu": "Lalu Lomdi: clever orange fox with blue cap, 3D cartoon",
}
SUFFIX = "soft 3D cartoon, warm sunlight, Indian forest, same character design, no text"
VOICES = {  # English TTS voices, distinct per character
 "Narrator": ("avocado_v2:casper", 94, 1.0),        # warm storyteller
 "Chotu":    ("avocado_v2:lumi", 108, 1.20),        # bright, energetic, pitched up
 "Granny":   ("avocado_v2:myrtle", 88, 0.94),       # soft, kindly feminine
 "Lalu":     ("avocado_v2:vincent", 100, 0.90),     # sly masculine, pitched down
}
# base: discovery|mud|plant|feast ; focus: (cx,cy,zoom) crop centre
SCENES = [
 ("discovery",(0.5,0.45,1.0),"sun","Dry forest, cracked ground, one mango tree",
  [("Narrator","Ek garam garmi ke din, jungle bilkul sookha tha. Nadi patli thi, patte thake hue the, aur sab janwar aam ke ped ki taraf dekh rahe the."),
   ("Narrator","Us ped par sirf ek hi aam bacha tha. Ek bada, peela, meetha aam. Aur use sabse pehle dekha chhote se Chotu ne.")]),
 ("discovery",(0.62,0.4,1.5),"sparkle","Chotu flies to the mango, eyes shining",
  [("Chotu","Wah! Itna bada aam! Yeh toh mera hai, sirf mera! Main ise khaunga, akele, bina kisi ko diye!"),
   ("Narrator","Chotu khushi se gol gol ghoom gaya. Uske laal scarf ne hawa mein naach kiya, aur uski aankhen aam se hat hi nahi rahi thi.")]),
 ("discovery",(0.35,0.55,1.4),"none","Chotu looks around, hides mango under leaves",
  [("Narrator","Lekin Chotu ne idhar udhar dekha. Kahin koi dekh toh nahi raha? Phir usne aam ko patto ke neeche chhupa diya."),
   ("Chotu","Chupke se rakhta hoon. Kisi ko pata nahi chalega. Shaam ko aaram se khaunga, pura aam, akele!")]),
 ("mud",(0.82,0.35,1.5),"none","Lalu fox peeks slyly from bush",
  [("Narrator","Par jhaadi ke peeche do chamakti aankhen sab dekh rahi thi. Woh tha Lalu Lomdi, jungle ka sabse chaalaak dost."),
   ("Lalu","Hmm, Chotu kuch chhupa raha hai. Aur jahan Chotu chhupaye, wahan kuch meetha zaroor hota hai.")]),
 ("discovery",(0.5,0.5,1.2),"none","Lalu talks sweetly, Chotu guards leaves",
  [("Lalu","Arre Chotu bhai, aaj tum bahut khush lag rahe ho. Koi khaas baat hai kya? Mujhe bhi batao na."),
   ("Chotu","Nahi nahi, kuch nahi! Main toh bas hawa kha raha hoon. Tum jao, apna kaam karo!")]),
 ("mud",(0.7,0.45,1.3),"none","Lalu points at sky, tricking Chotu",
  [("Lalu","Achha? Toh woh upar baadal mein jo bada sa aam dikh raha hai, woh bhi kuch nahi hai kya?"),
   ("Narrator","Chotu ne turant upar dekha. Baadal mein aam? Kahan? Aur bas wahi ek pal Lalu ko chahiye tha.")]),
 ("mud",(0.5,0.6,1.2),"none","Lalu grabs mango and runs toward river",
  [("Narrator","Lalu ne patte hataye, aam uthaya, aur nadi ki taraf bhaag gaya. Uske neele cap ke peeche dhool udti rahi."),
   ("Chotu","Ruko! Mera aam! Lalu, wapas karo! Woh mera tha, maine pehle dekha tha!")]),
 ("mud",(0.45,0.65,1.4),"splash","Mango slips, falls into river mud",
  [("Narrator","Lekin nadi kinare keechad tha. Lalu ka pair fisla, aam haath se chhoota, aur seedha keechad mein ja gira."),
   ("Lalu","Arre nahi! Aam keechad mein gir gaya. Ab yeh kisi ke kaam ka nahi raha.")]),
 ("mud",(0.35,0.55,1.5),"none","Chotu sad beside muddy mango",
  [("Chotu","Mera aam... ab main kya khaunga? Tumne sab kharab kar diya, Lalu. Main bahut udaas hoon."),
   ("Narrator","Chotu keechad wale aam ko dekhta raha. Na Chotu ko mila, na Lalu ko. Lalach ne dono ko khaali haath kar diya.")]),
 ("plant",(0.22,0.55,1.4),"none","Dadi turtle arrives slowly, kind smile",
  [("Narrator","Tabhi dheere dheere Dadi Kachua aayi. Unke gol chashme chamke, aur unhone pyaar se dono ko dekha."),
   ("Dadi","Baccho, rona band karo. Aam gaya, lekin aam ka beej abhi bhi yahin hai. Beej matlab naya ped.")]),
 ("plant",(0.45,0.6,1.3),"seed","Dadi shows seed, Chotu listens",
  [("Chotu","Beej se ped? Dadi, isme toh bahut din lagenge. Mujhe aam aaj chahiye tha, abhi!"),
   ("Dadi","Beta, jo cheez sabke saath baanti jaati hai, woh badhti hai. Jo chhupai jaati hai, woh keechad mein gir jaati hai.")]),
 ("plant",(0.5,0.55,1.15),"seed","All three plant seed together",
  [("Narrator","Dadi ne mitti khodi. Chotu ne beej rakha. Lalu ne sharmate hue mitti daali. Teeno ne milkar beej boya."),
   ("Lalu","Chotu, mujhe maaf kar do. Maine chaalaaki ki, aur hum dono ka nuksaan ho gaya.")]),
 ("plant",(0.65,0.5,1.3),"water","Watering the seed with small can",
  [("Chotu","Theek hai Lalu, maaf kiya. Lekin ab paani roz tum bhi laoge, sirf main nahi!"),
   ("Narrator","Har subah Chotu paani laata, Lalu mitti naram karta, aur Dadi beej ko kahani sunati. Jungle hasne laga.")]),
 ("discovery",(0.5,0.35,1.1),"rain","Dark clouds gather, first rain drops",
  [("Narrator","Phir ek din kaale baadal aaye. Hawa thandi hui, patte naache, aur pehli baarish ki boondein girne lagi."),
   ("Chotu","Baarish! Dadi, baarish aa gayi! Hamara beej ab jaag jayega, hai na?")]),
 ("plant",(0.5,0.7,1.6),"sprout","Tiny green sprout rises from soil",
  [("Narrator","Kuch din baad mitti se ek chhoti si hari patti nikli. Chotu khushi se cheekh utha, aur Lalu gol ghoom gaya."),
   ("Dadi","Dekha baccho? Pyaar aur sabr se boya gaya beej kabhi khaali nahi jaata.")]),
 ("feast",(0.5,0.35,1.1),"none","Tree grows tall, green forest returns",
  [("Narrator","Din beete, hafte beete. Chhota paudha ped bana, ped par patte aaye, aur jungle phir hara bhara ho gaya."),
   ("Narrator","Aur phir ek subah, ped par ek nahi, dus nahi, bahut saare peele aam chamak rahe the.")]),
 ("feast",(0.35,0.55,1.4),"sparkle","Chotu amazed at many mangoes",
  [("Chotu","Itne saare aam! Dadi, yeh toh jaadu hai! Ek beej se itna bada ped aur itne aam!"),
   ("Dadi","Jaadu nahi beta, baantne ka kamaal hai. Ab batao, pehla aam kise doge?")]),
 ("feast",(0.55,0.55,1.25),"none","Chotu gives first mango slice to Dadi and Lalu",
  [("Narrator","Chotu ne pehla aam toda. Pehla tukda Dadi ko diya, dusra Lalu ko, aur phir sab doston ko bulaya."),
   ("Chotu","Aao sab aao! Aaj aam ki party hai! Koi akela nahi khayega, sab milkar khayenge!")]),
 ("feast",(0.5,0.5,1.0),"none","All animals sharing feast on banana leaves",
  [("Narrator","Khargosh aaya, bandar aaya, gilhari aayi. Kele ke patto par aam ke tukde saj gaye, aur jungle meetha ho gaya."),
   ("Lalu","Chotu, akele khaane se zyada maza sabke saath khaane mein hai. Yeh main aaj samjha.")]),
 ("feast",(0.3,0.5,1.5),"none","Dadi smiles, Chotu hugs scarf happily",
  [("Dadi","Yaad rakho baccho, jo baant-ta hai, woh kabhi akela nahi rehta. Uske dost hi uski sabse badi daulat hain."),
   ("Chotu","Samajh gaya Dadi! Agli baar jo milega, pehle doston ko dunga, phir khud khaunga!")]),
 ("feast",(0.5,0.45,1.15),"sun","Sunset over mango tree, animals together",
  [("Narrator","Us shaam suraj doob raha tha, ped ke neeche hasi goonj rahi thi, aur Chotu ka dil aam se bhi zyada meetha tha."),
   ("Narrator","Toh doston, jab bhi kuch achha mile, use baanto. Khushi baantne se badhti hai, aur dost hamesha saath rehte hain.")]),
]

EN = [
[("Narrator","On a hot summer day, the whole forest was dry. The river was thin, the leaves were tired, and every animal was looking at the mango tree."),
 ("Narrator","On that tree, only one mango was left. One big, golden, sweet mango. And the first one to see it was little Chotu.")],
[("Chotu","Wow! Such a big mango! This is mine, only mine! I will eat it all alone, without giving it to anyone!"),
 ("Narrator","Chotu spun around with joy. His red scarf danced in the wind, and his eyes could not leave the mango.")],
[("Narrator","But then Chotu looked left and right. Was anyone watching? Then he hid the mango under some leaves."),
 ("Chotu","I will hide it quietly. Nobody will know. In the evening I will eat the whole mango, all by myself!")],
[("Narrator","But behind the bush, two shining eyes were watching everything. It was Lalu the Fox, the cleverest friend in the forest."),
 ("Lalu","Hmm, Chotu is hiding something. And where Chotu hides something, there is always something sweet.")],
[("Lalu","Hey Chotu, my friend, you look very happy today. Is there something special? Tell me also, please."),
 ("Chotu","No, no, nothing at all! I am just enjoying the wind. You go and do your own work!")],
[("Lalu","Really? Then what about that big mango I can see up there in the clouds? Is that also nothing?"),
 ("Narrator","Chotu quickly looked up. A mango in the clouds? Where? And that one small moment was all Lalu needed.")],
[("Narrator","Lalu pushed the leaves, grabbed the mango, and ran towards the river. Dust flew behind his blue cap."),
 ("Chotu","Stop! My mango! Lalu, give it back! It was mine, I saw it first!")],
[("Narrator","But near the river, the ground was muddy. Lalu slipped, the mango fell from his hands, and splash, it landed in the mud."),
 ("Lalu","Oh no! The mango fell in the mud. Now it is no use to anyone.")],
[("Chotu","My mango... now what will I eat? You spoiled everything, Lalu. I am so sad."),
 ("Narrator","Chotu kept looking at the muddy mango. Chotu did not get it, Lalu did not get it. Greed left both of them empty-handed.")],
[("Narrator","Just then, slowly and gently, Granny Turtle arrived. Her round glasses shone, and she smiled kindly at both of them."),
 ("Granny","Children, stop crying. The mango is gone, but the mango seed is still here. A seed means a new tree.")],
[("Chotu","A tree from a seed? Granny, that will take so many days. I wanted a mango today, right now!"),
 ("Granny","My child, what we share with everyone keeps growing. What we hide away falls into the mud.")],
[("Narrator","Granny dug the soil. Chotu placed the seed. Lalu, feeling sorry, covered it with earth. Together, they planted the seed."),
 ("Lalu","Chotu, please forgive me. I played a trick, and we both lost because of it.")],
[("Chotu","Okay Lalu, I forgive you. But now you will also bring water every day, not only me!"),
 ("Narrator","Every morning Chotu brought water, Lalu softened the soil, and Granny told stories to the seed. The forest began to smile.")],
[("Narrator","Then one day, dark clouds came. The wind turned cool, the leaves danced, and the first raindrops began to fall."),
 ("Chotu","Rain! Granny, the rain has come! Now our seed will wake up, will it not?")],
[("Narrator","A few days later, a tiny green leaf came out of the soil. Chotu shouted with joy, and Lalu spun around happily."),
 ("Granny","See, children? A seed planted with love and patience never goes to waste.")],
[("Narrator","Days passed, and weeks passed. The little plant became a tree, leaves filled its branches, and the forest turned green again."),
 ("Narrator","And then one morning, the tree had not one mango, not ten mangoes, but so many golden mangoes shining in the sun.")],
[("Chotu","So many mangoes! Granny, this is magic! One small seed, and such a big tree with so many mangoes!"),
 ("Granny","Not magic, my child. This is the wonder of sharing. Now tell me, who will get the first mango?")],
[("Narrator","Chotu picked the first mango. He gave the first piece to Granny, the second piece to Lalu, and then called all his friends."),
 ("Chotu","Come, everyone, come! Today is a mango party! Nobody will eat alone, we will all eat together!")],
[("Narrator","The rabbit came, the monkey came, the squirrel came. Mango pieces were served on banana leaves, and the whole forest turned sweet."),
 ("Lalu","Chotu, eating together is so much more fun than eating alone. I understood this today.")],
[("Granny","Remember, children, when you share, you never stay alone. Your friends are your greatest treasure."),
 ("Chotu","I understand, Granny! Next time, whatever I get, I will give to my friends first, and then eat myself!")],
[("Narrator","That evening, the sun was setting, laughter was echoing under the tree, and Chotu's heart was sweeter than any mango."),
 ("Narrator","So friends, whenever you get something good, share it. Happiness grows when we share it, and friends always stay with us.")],
]

# English dialogue override (Yaseen: English only), same scene visuals/actions
SCENES=[(b,f,o,act,EN[i]) for i,(b,f,o,act,_) in enumerate(SCENES)]

def run(cmd, **kw):
    print("+", " ".join(map(str, cmd))[:180], flush=True)
    subprocess.run(cmd, check=True, **kw)

def dur(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]))

def frame_prompt(scene):
    chars = [LOCK[c] for c in LOCK if c in scene[3] or c in " ".join(t for _,t in scene[4])]
    return f"16:9 wide scene, {scene[3]}. " + " ".join(chars) + f". {SUFFIX}"

def make_frame(base_img, focus, overlay, out, title=None):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    W,H = 1920,1080
    if base_img and Path(base_img).exists():
        im = Image.open(base_img).convert("RGB")
    else:
        im = Image.new("RGB",(W,H),(135,206,235))
        d=ImageDraw.Draw(im); d.rectangle([0,H*0.62,W,H],fill=(90,160,70))
    cx,cy,zoom = focus
    w,h = im.size; cw,ch = int(w/zoom), int(h/zoom)
    x = min(max(int(cx*w-cw/2),0),w-cw); y = min(max(int(cy*h-ch/2),0),h-ch)
    im = im.crop((x,y,x+cw,y+ch)).resize((W,H), Image.LANCZOS)
    if overlay=="rain":
        im = ImageEnhance.Brightness(im).enhance(0.82)
        d=ImageDraw.Draw(im,"RGBA")
        import random; random.seed(7)
        for _ in range(260):
            rx,ry=random.randint(0,W),random.randint(0,H)
            d.line([rx,ry,rx-14,ry+52],fill=(190,220,255,150),width=3)
    d=ImageDraw.Draw(im,"RGBA")
    if overlay=="sun":
        d.ellipse([W-330,50,W-130,250],fill=(255,214,64,235))
    if overlay=="sparkle":
        import random; random.seed(3)
        for _ in range(36):
            sx,sy=random.randint(80,W-80),random.randint(60,620); r=random.randint(6,16)
            d.polygon([(sx,sy-r),(sx+r//3,sy-r//3),(sx+r,sy),(sx+r//3,sy+r//3),(sx,sy+r),(sx-r//3,sy+r//3),(sx-r,sy),(sx-r//3,sy-r//3)],fill=(255,235,150,220))
    if overlay=="sprout":
        d.line([W//2,H-140,W//2,H-300],fill=(46,160,67),width=14)
        d.ellipse([W//2-120,H-360,W//2,H-280],fill=(80,200,90))
        d.ellipse([W//2,H-380,W//2+120,H-300],fill=(60,185,80))
    if title:
        d.rectangle([0,0,W,H],fill=(20,40,25,110))
        try: f=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",118)
        except: f=ImageFont.load_default()
        for i,line in enumerate(title):
            tw=d.textlength(line,font=f)
            d.text(((W-tw)/2,300+i*150),line,font=f,fill=(255,240,180),stroke_width=6,stroke_fill=(60,35,10))
    im.save(out,quality=90)

def ass_time(s):
    return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",default=str(Path.home()/"workspace/your_files/moral-story-chotu"))
    ap.add_argument("--frames-ai",default="")
    ap.add_argument("--skip-tts",action="store_true")
    a=ap.parse_args()
    out=Path(a.out); (out/"frames").mkdir(parents=True,exist_ok=True)
    work=out/"work"; work.mkdir(exist_ok=True)
    bases={}
    if a.frames_ai:
        for p in Path(a.frames_ai).glob("*.webp"):
            for k in ("discovery","mud","plant","feast"):
                pass
        # map by known generation order filenames passed via bases.json if present
        bj=Path(a.frames_ai)/"bases.json"
        if bj.exists(): bases=json.loads(bj.read_text())
    words=sum(len(t.split()) for s in SCENES for _,t in s[4])
    print(f"scenes={len(SCENES)} spoken_words={words}")
    # script.md
    md=["# Chotu and the Last Mango\n",f"Moral: When you share, you never stay alone.\nSpoken words: {words}\n"]
    for i,s in enumerate(SCENES,1):
        md.append(f"\n## Scene {i}: {s[3]}\nFrame prompt: {frame_prompt(s)}\n")
        for sp,t in s[4]: md.append(f"- **{sp}:** {t}")
    (out/"script.md").write_text("\n".join(md))
    # frames
    for i,s in enumerate(SCENES,1):
        make_frame(bases.get(s[0]),s[1],s[2],out/"frames"/f"scene{i:02d}.jpg")
    make_frame(bases.get("discovery"),(0.55,0.42,1.05),"sparkle",work/"title.jpg",title=["Chotu and","the Last Mango"])
    make_frame(bases.get("feast"),(0.5,0.5,1.0),"sun",work/"moral.jpg",title=["When you share,","you never","stay alone"])
    # TTS per line
    lines=[]  # (scene_idx, speaker, text, wav, duration)
    for i,s in enumerate(SCENES,1):
        for j,(sp,t) in enumerate(s[4]):
            mp3=work/f"s{i:02d}_{j}.mp3"; wav=work/f"s{i:02d}_{j}.wav"
            if not a.skip_tts and not mp3.exists():
                voice,speed,pitch=VOICES[sp]
                run(["/opt/hatch/bin/tts","speak","--voice",voice,"--language","en",
                     "--speed",str(speed),"--output",str(mp3),"--text-stdin"],
                    input=t.encode())
            if not wav.exists():
                voice,speed,pitch=VOICES[sp]
                run(["ffmpeg","-y","-v","error","-i",str(mp3),
                     "-af",f"asetrate=48000*{pitch},aresample=48000,atempo={0.68/pitch:.4f},apad=pad_dur=0.35",
                     "-ar","48000","-ac","1",str(wav)])
            lines.append((i,sp,t,wav,dur(wav)))
    total=sum(l[4] for l in lines)
    print(f"voice_total={total:.1f}s")
    # scene durations
    scene_dur={i:sum(l[4] for l in lines if l[0]==i) for i in range(1,len(SCENES)+1)}
    TITLE_D, MORAL_D = 3.2, 4.5
    # captions ASS
    events=[]; t=TITLE_D
    for i,sp,text,wav,d in lines:
        words=text.split(); tot=sum(len(w)+1 for w in words)
        cap=f"{{\\b1}}{sp}:{{\\b0}} " + " ".join(
            f"{{\\k{max(8,int(d*100*(len(w)+1)/tot))}}}{w}" for w in words)
        events.append(f"Dialogue: 0,{ass_time(t)},{ass_time(t+d-0.05)},Cap,,0,0,0,,{cap}")
        t+=d
    events.append(f"Dialogue: 0,{ass_time(t)},{ass_time(t+MORAL_D)},Cap,,0,0,0,,Moral: When you share, you never stay alone.")
    ass=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,54,&H00FFFFFF,&H0000FFFF,&H00141414,&H64000000,0,0,0,0,100,100,0,0,1,5,2,2,90,90,64,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""+"\n".join(events)+"\n"
    (work/"captions.ass").write_text(ass)
    # voice track: silence title + lines + moral silence
    concat=work/"voice.txt"
    with open(concat,"w") as f:
        run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t",str(TITLE_D),str(work/"sil_t.wav")])
        run(["ffmpeg","-y","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t",str(MORAL_D),str(work/"sil_m.wav")])
        f.write(f"file '{work/'sil_t.wav'}'\n")
        for *_,wav,d in lines: f.write(f"file '{wav}'\n")
        f.write(f"file '{work/'sil_m.wav'}'\n")
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(concat),"-c:a","pcm_s16le",str(work/"voice.wav")])
    full=TITLE_D+total+MORAL_D
    # gentle music bed: chord pad progression synthesised
    run(["ffmpeg","-y","-v","error",
         "-f","lavfi","-i",f"sine=frequency=261.63:duration={full}",
         "-f","lavfi","-i",f"sine=frequency=329.63:duration={full}",
         "-f","lavfi","-i",f"sine=frequency=392.00:duration={full}",
         "-f","lavfi","-i",f"sine=frequency=523.25:duration={full}",
         "-filter_complex","[0][1][2][3]amix=inputs=4:normalize=0,tremolo=f=0.25:d=0.6,lowpass=f=900,volume=0.055,afade=t=in:d=2,afade=t=out:st="+str(full-3)+":d=3[m]",
         "-map","[m]","-ar","48000",str(work/"music.wav")])
    # video segments Ken Burns
    segs=[]
    # animated sprites (leaf / sparkle / rain) drawn once, overlaid moving per scene
    from PIL import Image as _Im, ImageDraw as _Dr
    def sprite(name, draw):
        im=_Im.new("RGBA",(90,90),(0,0,0,0)); draw(_Dr.Draw(im)); im.save(work/name)
    sprite("leaf.png", lambda d: d.ellipse([10,30,80,62],fill=(90,190,80,220)))
    sprite("spark.png", lambda d: d.polygon([(45,2),(54,36),(88,45),(54,54),(45,88),(36,54),(2,45),(36,36)],fill=(255,230,130,235)))
    sprite("drop.png", lambda d: d.polygon([(45,4),(72,58),(45,86),(18,58)],fill=(150,205,255,220)))
    sprite("mango.png", lambda d: (d.ellipse([14,22,76,84],fill=(250,180,40,255)), d.ellipse([40,4,66,26],fill=(70,170,70,255))))
    SPR={"rain":"drop.png","sparkle":"spark.png","sun":"spark.png","sprout":"leaf.png",
         "seed":"mango.png","water":"drop.png","splash":"drop.png"}
    def seg(img,d,outp,zoom_in=True,overlay="none",pan=1):
        frames=int(d*30)
        z=f"min(1.02+0.13*on/{frames},1.15)" if zoom_in else f"max(1.15-0.13*on/{frames},1.02)"
        xexpr=f"iw/2-(iw/zoom/2)+{pan}*60*sin(on/{frames}*3.14159)"
        yexpr=f"ih/2-(ih/zoom/2)-30*sin(on/{frames}*3.14159)"
        base=(f"scale=2112:1188,zoompan=z='{z}':x='{xexpr}':y='{yexpr}':d={frames}:s=1920x1080:fps=30")
        spr=SPR.get(overlay,"leaf.png")
        fc=(f"[0:v]{base}[bg];[1:v]format=rgba[s1];[2:v]format=rgba[s2];"
            f"[bg][s1]overlay=x='mod(300+140*t,2100)-100':y='mod(120+90*t,900)':eval=frame[o1];"
            f"[o1][s2]overlay=x='mod(1600-110*t,2100)-100':y='mod(500+70*t,950)':eval=frame,format=yuv420p[v]")
        run(["ffmpeg","-y","-v","error","-loop","1","-i",str(img),
             "-loop","1","-i",str(work/spr),"-loop","1","-i",str(work/spr),
             "-filter_complex",fc,"-map","[v]","-t",str(d),
             "-c:v","libx264","-preset","veryfast","-crf","19","-r","30",str(outp)])
        segs.append(outp)
    seg(work/"title.jpg",TITLE_D,work/"seg_title.mp4")
    for i in range(1,len(SCENES)+1):
        seg(out/"frames"/f"scene{i:02d}.jpg",scene_dur[i],work/f"seg{i:02d}.mp4",zoom_in=(i%2==1),overlay=SCENES[i-1][2],pan=1 if i%2 else -1)
    seg(work/"moral.jpg",MORAL_D,work/"seg_moral.mp4",zoom_in=False)
    vcat=work/"video.txt"; vcat.write_text("".join(f"file '{s}'\n" for s in segs))
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(vcat),"-c","copy",str(work/"video.mp4")])
    final=out/"chotu-and-the-last-mango.mp4"
    run(["ffmpeg","-y","-v","error","-i",str(work/"video.mp4"),"-i",str(work/"voice.wav"),"-i",str(work/"music.wav"),
         "-filter_complex",f"[0:v]subtitles={work/'captions.ass'}[v];[1:a][2:a]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
         "-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast","-crf","20","-profile:v","high",
         "-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart","-shortest",str(final)])
    # vertical cut
    vert=out/"chotu-vertical-9x16.mp4"
    run(["ffmpeg","-y","-v","error","-i",str(final),
         "-vf","crop=ih*9/16:ih,scale=1080:1920","-c:v","libx264","-preset","veryfast","-crf","20",
         "-c:a","copy","-movflags","+faststart",str(vert)])
    # thumbnail
    from PIL import Image, ImageDraw, ImageFont
    im=Image.open(out/"frames"/"scene02.jpg").convert("RGB").resize((1280,720))
    d=ImageDraw.Draw(im,"RGBA"); d.rectangle([0,470,1280,720],fill=(20,40,20,165))
    try: f=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",84)
    except: f=ImageFont.load_default()
    d.text((44,492),"CHOTU AND THE LAST MANGO",font=f,fill=(255,224,92),stroke_width=5,stroke_fill=(60,35,10))
    im.save(out/"thumbnail.jpg",quality=92)
    (out/"upload-pack.md").write_text(f"""# Upload pack - Chotu and the Last Mango
Title: Chotu and the Last Mango | Moral Story for Kids | Sharing is Caring
Duration target: ~5 min, 16:9 + vertical cut included.
Description: In a dry summer forest, only one mango was left. Chotu hid it, Lalu the Fox played a trick, and the mango fell in the mud. Then Granny Turtle taught them a beautiful lesson - when you share, you never stay alone. An original English moral story with Chotu, Granny Turtle and Lalu the Fox.
Tags: moral story, kids story, english story, chotu, sharing story, bedtime story, cartoon story, mango story, animal story
Made for kids: YES - set audience as made for kids in YouTube Studio. Original story, art and voices; upload-safe.
Pinned comment: Kids, what is your favourite thing to share with your friends?
""")
    print(json.dumps({"final":str(final),"vertical":str(vert),"duration":dur(final),
                      "scenes":len(SCENES),"words":words},indent=2))

if __name__=="__main__":
    main()
