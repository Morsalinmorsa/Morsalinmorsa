# Golpo Gram (গল্প গ্রাম): YouTube channel kit

**Golpo Gram** means "Story Village". It is a kids' channel with short moral stories in English and Bangla, made
with Morsalin Animation Studio. The characters are cartoon people: Tara, Arif, Dadu and Nanu.

Search YouTube for "Golpo Gram" before you create the channel. If the name is taken, pick a backup:
**Golpo Para Kids**, **Tara's Story Village** or **Little Golpo**. To remake the art with the new name, run
`python -m studio.branding --name "New Name" --bn "নতুন নাম"`.

## Files

| File | Use on YouTube | Size |
|------|----------------|------|
| `logo.png` | Profile picture (Customization → Branding → Picture) | 800×800 |
| `banner.png` | Banner image (Customization → Branding → Banner). The text is inside the safe area for phone, PC and TV. | 2560×1440 |
| `watermark.png` | Video watermark (Customization → Branding → Video watermark) | 150×150 |
| `thumbnail_episode1.png` | Thumbnail for episode 1, if you upload it as a normal video | 1280×720 |

The end card of every video now shows the logo, "The End", the channel name and a red
"Subscribe for a new story!" button. There is no editor credit.

## Channel set-up (about 10 minutes)

1. Go to youtube.com → profile picture → **Create a channel** → choose **Use a custom name** → `Golpo Gram`.
2. Handle: `@GolpoGram` (or `@GolpoGramKids` if the first one is taken).
3. Upload `logo.png`, `banner.png` and `watermark.png` under **Customization → Branding**.
4. Paste the description below under **Customization → Basic info**.
5. **Settings → Channel → Advanced settings → Audience**: choose **Yes, set this channel as made for kids**.
   YouTube requires this for children's cartoons.
6. **Settings → Channel → Basic info → Keywords**: paste the keywords below.

### Channel description

```
Welcome to Golpo Gram (গল্প গ্রাম), the story village! 🏡

Short animated moral stories for kids, in English and Bangla. Meet Tara, Arif, Dadu and Nanu, and learn about
kindness, sharing, honesty and patience, one little story at a time.

📅 A new story every week
🌏 English & বাংলা
👨‍👩‍👧 Safe and friendly for the whole family

গল্প গ্রামে স্বাগতম! ছোটদের জন্য ছোট ছোট নীতিকথার কার্টুন গল্প, ইংরেজি আর বাংলায়।
তারা, আরিফ, দাদু আর নানুর সাথে শিখুন দয়া, ভাগ করে নেওয়া, সততা আর ধৈর্য।
প্রতি সপ্তাহে নতুন গল্প। সাবস্ক্রাইব করুন! 🔔
```

### Keywords

```
kids stories, moral stories, bedtime stories, cartoon for kids, short stories for kids, english stories,
bangla cartoon, bangla golpo, rupkothar golpo, kids animation, kindness, golpo gram
```

## Episode 1 upload (Shorts)

- **File:** `morsalin-animation-studio/demo/Tara_and_the_Rolling_Mangoes_1080x1920.mp4`. It is vertical and
  under 60 s, so YouTube makes it a Short automatically.
- **Title:** `Tara and the Rolling Mangoes 🥭 | Kindness Story for Kids #shorts`
- **Description:**
  ```
  Dadu trips and his mangoes roll everywhere! Will Tara stop to help, even on the way to the school fair? 🥭
  A short moral story about kindness for kids.

  Lesson: helping others makes every day brighter. 💛

  #kidsstories #moralstories #shorts #kindness #cartoon #golpogram
  ```
- **Audience:** Yes, it's made for kids.
- **Altered or synthetic content:** No. This box is for realistic-looking people and events; a cartoon does
  not need it.
- **Captions:** Subtitles → Upload file → `Tara_and_the_Rolling_Mangoes.srt` (English).
- **Tags:** kids story, moral story, kindness, cartoon, short story, golpo gram

## Making the next episodes

1. Open the studio (`launch.bat`) and write a new story in tab 1. One line is one scene. You can also choose
   **Write a story from my idea**, for example: `Arif finds a lost ball and gives it back, teach honesty`.
2. Pick the hero and friend: Tara, Arif, Dadu or Nanu, or make a new person with **New character** →
   Species **human**, then set skin, hair colour and hair style.
3. Set **Channel name** = `Golpo Gram` and leave **Credit line** empty.
4. Render a **Draft** first, then the **Final 1080p** video, and upload it as above.
5. For a Bangla episode, set Language = Bangla. You need internet, because Bangla voices come from Edge TTS.

### Ideas for the next 6 episodes

| # | Title | Lesson |
|---|-------|--------|
| 2 | Arif and the Lost Ball | Honesty: give back what isn't yours |
| 3 | Nanu's Flower Garden | Patience: good things take time |
| 4 | Tara Shares Her Books | Sharing makes friends |
| 5 | Arif Says Sorry | Saying sorry fixes hurt feelings |
| 6 | The Gift Box for Dadu | Kindness to elders |
| 7 | Tara and Arif Clean the Village | Teamwork |

Post 2–3 Shorts a week at the same time, for example 6 pm Bangladesh time. Make Bangla versions of the same
stories too: they reach a different audience and need no new art.
