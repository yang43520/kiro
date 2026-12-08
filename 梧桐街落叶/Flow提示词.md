# 秋日梧桐街的车流与落叶：Google Flow（Veo 3.1）提示词

依据《秋日梧桐街的车流与落叶》主文件改写。Veo 单段最长 8 秒，所以 12 秒的片子分成两步：先生成第一段 8 秒，再用 Extend 接一段，最后剪到 12 秒。设置：16:9，Veo 3.1 Quality。

## 可选：先做一张起始帧（Frames to Video 用）

```
Photorealistic still, eye-level 1.2 m above the road, 35mm lens, looking straight down a quiet two-way four-lane street in an old district of Shanghai in late autumn, about 10 a.m. Rows of mature London plane trees on both curbs, thick trunks with peeling camouflage bark in grey-brown, pale olive and cream patches, set in square tree pits with rusty cast-iron grates. Their branches meet 12 m overhead into a golden tunnel of five-lobed leaves; sunlight from the front right breaks through the canopy into sharp dappled light on the asphalt. A layer of fallen golden and brown leaves covers the road edges, crushed darker in the wheel tracks. A dark grey sedan taxi drives 8 m ahead in the right lane. Beyond the trees: 4 m sidewalks of grey square pavers, then ground-floor shops in 3–6 storey buildings: a red-brick villa with a café, a beige 1980s apartment block with enclosed balconies, air-conditioner units and a fruit stand, a grey terrazzo lane house with a flower shop, a cream stucco corner building with a green bakery shopfront and striped awning. Shop signs show only simple icons, no readable text. No people, no animals. Clear air, no haze, natural colors, documentary realism.
```

## 第一段（0–8 秒）

```
Photorealistic documentary tracking shot, one continuous take, 35mm lens at f/4, camera 1.2 m above the road moving forward at a steady 30 km/h behind a dark grey sedan taxi, through a two-way four-lane street lined with old London plane trees in late autumn Shanghai, about 10 a.m. The trees' peeling grey, olive and cream bark passes 3 m to the right; their golden canopies meet overhead in a long tunnel, and sunlight from the front right falls through the leaves as sharp moving dapples on the asphalt and car roofs. Fallen golden five-lobed leaves lie along the road, crushed darker in the wheel tracks. Beyond the trees, a 4 m paver sidewalk and small shops: a café in a red-brick villa, a fruit stand with oranges and persimmons, a convenience store, a flower shop with metal buckets of flowers. At about 3 seconds a dark green and cream 12 m electric city bus comes the other way and passes about 5 m to the left; its wake lifts hundreds of leaves off the road, tumbling and spinning toward the camera and onto the right sidewalk. Ahead, the traffic light at the intersection turns yellow then red, brake lights come on one by one, the taxi dips its nose and the camera slows smoothly to a stop about 5 m behind it at the stop line. Every car has tinted windows; no people, no animals, no readable text on any sign or vehicle. Natural sunlight, clear air, realistic materials with real wear: patched asphalt, chipped curbs, rusty tree grates, water stains under windows. Ambient sound: tyres on asphalt, a passing electric bus, rustling leaves.
```

## 第二段（Extend，接着第一段，约 7 秒）

```
Continue the same shot without a cut. The camera stays stopped behind the taxi at the red light. A gust of wind sweeps along the street from behind: the plane trees sway one after another, seed balls swing on their stalks, and a large batch of golden leaves comes off the canopy, spiralling down slowly onto car roofs, the road and the shop awnings. To the front right, about 7 m away, a corner bakery in a cream stucco building: dark green metal sign board with only a gold wheat icon, striped cream and green awning holding a few leaves, a tall shop window with shelves of bread and croissants under a warm pendant lamp, a small chalkboard with a drawn loaf, two potted olive trees. Leaves on the sidewalk slide across the grey pavers and pile up at the bakery door. The light turns green; the taxi pulls away, its tyres flipping the fresh leaves, and the camera rises gently and drifts forward, revealing the plane-tree avenue continuing beyond the intersection with distant apartment towers at the end. The last few leaves are still turning in the air. Same lighting and colors as before; no people, no animals, no readable text.
```

## 拼接

两段接好以后总长约 15 秒，在 Flow 的 Scene Builder 里剪到 12 秒：保留第 0–12 秒，结尾停在出租车驶过停车线、最后几片叶子还在空中的时候。

## 和主文件不一样的地方

- 坐标、色号、关键帧、材质参数这些是写给 Blender 的，Veo 读不懂，都换成了画面上的说法（"右前方的阳光""约 5 米外擦过"）。
- Veo 会自带声音，提示词里写了环境声；不要声音就删掉最后一句 Ambient sound，或者导出时去掉音轨。
- Veo 擅长生成人，主文件"画面里没有人"是因为 skill 的规定。想让街道更真实，可以把 "no people" 改成 "a few pedestrians walking on the sidewalks, cyclists in the bike lane"。
