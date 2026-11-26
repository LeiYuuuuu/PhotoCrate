"""留出题：第二轮训练之前写好，写法和 items.py 一样。看过 items.py 的错题之后才改的数据，所以那套只能当开发集；
这一套在最后评分之前不看逐题结果，也不拿来训练（gen_data.leaks 会删掉相近的说法）。
2026-11-25 第二轮评分之后已经看过错题：以后再改数据，这套也只能当开发集，要另写新的留出题。"""
RAW = """
# 直白
亮度往上提 = bright+
再暗一些 = bright-
反差大一点 = contrast+
对比柔和些 = contrast-
往暖色走 = warm+
调成冷色 = warm-
色彩鲜艳点 = sat+
颜色素一点 = sat-
亮部收一收 = hi-
阴影里的细节拉出来 = sh+
黑色再实一点 = black-|sh-
加点锐度 = detail+
柔焦一点 = detail-
把噪点去掉 = denoise+
做点颗粒质感 = grain+
边角压暗 = vignette-
四个角提亮 = vignette+
转成单色 = sat--
蓝天更蓝 = sky_C+
树叶更翠绿 = green_C+
肤色亮一点 = skin_L+
肤色红润些 = skin_a+|skin_C+
往洋红偏一点 = tint+
整体加一点绿 = tint-
抬高黑场，做哑光 = black+
天空颜色淡一些 = sky_C-
绿植颜色收一点 = green_C-
# 抱怨
画面黑漆漆的 = bright+|sh+
照片亮得晃眼 = bright-|hi-
天上云的细节都没了 = hi-
头发黑成一团 = sh+|black+
看着没什么层次 = contrast+|black-|detail+
像隔了一层雾 = contrast+|black-|detail+
反差大得吓人 = contrast-
颜色太跳了 = sat-
颜色像褪了色一样没劲 = sat+
整体泛黄 = warm-
有点偏冷了 = warm+
色温太高了，黄黄的 = warm-
白墙都发蓝了 = warm+
画面发紫 = tint-
整体透着绿光 = tint+
脸色发青 = skin_a+|warm+|tint+|skin_b+
皮肤蜡黄蜡黄的 = skin_b-
脸上红得厉害 = skin_a-|skin_C-
皮肤太黑了 = skin_L+|sh+
草地绿得刺眼 = green_C-
天空灰白没颜色 = sky_C+|hi-
照片糊糊的 = detail+
锐得都有白边了 = detail-
晚上拍的全是噪点 = denoise+
四个角都黑了 = vignette+
颗粒太重了 = denoise+|clarity-
暗的地方一团黑 = sh+|black+
窗外全白了 = hi-
雪拍得灰灰的 = bright+|contrast+|hi+
夜景拍得太亮，没有夜晚的感觉 = bright-
# 程度
亮那么一点点 = bright[1,9]
再亮一大截 = bright++
稍稍压暗 = bright[-9,-1]
暗得夸张一点 = bright--
轻轻加点暖 = warm[0.8,9]
特别特别暖 = warm++
冷一丢丢 = warm[-9,-0.8]
饱和度略加 = sat[2,20]
饱和度几乎去光，只剩一丝颜色 = sat[-97,-45]
对比微调高一点 = contrast[1.5,20]
极高反差 = contrast++
颗粒稍微来点 = grain[4,28]
暗角重一点 = vignette[-100,-28]
曝光减半档 = bright-
饱和度加 20 = sat+
高光 -50 = hi-
阴影加 30 = sh+
# 复合
亮一点，再冷一点 = bright+ warm-
暗一点，颜色浓一点 = bright- sat+
压暗高光，颜色鲜艳些 = hi- sat+
提亮阴影，降低对比 = sh+ contrast-
暖一点，加暗角 = warm+ vignette-
对比高一点，颜色淡一点 = contrast+ sat-
锐利一些同时降噪 = detail+ denoise+
提亮，但高光别溢出 = bright+ hi[-40,4.5]
整张暗下来，但阴影别死黑 = bright- black>=|sh>=
加对比但饱和度别变 = contrast+ sat[-6,6]
更暖一点，不要变亮 = warm+ bright<=
天空颜色更鲜，但皮肤别变 = sky_C+ skin_C[-8,8]
草更绿天更蓝 = green_C+ sky_C+
天空更蓝，对比再强一点 = sky_C+ contrast+
皮肤白一些，绿色淡一些 = skin_L+ green_C-
高光染点橙，阴影染点青 = hi_warm+ sh_warm-
暗部加点青 = sh_warm-|sh_tint-
亮部暖一些，其他不动 = hi_warm+ sh_warm~
黑白加颗粒 = sat-- grain+
黑白，柔和低反差 = sat-- contrast-
褪色一点，颜色淡一点，加颗粒 = black+ sat- grain+
提亮、去灰、加锐 = bright+ contrast+|black- detail+
压高光、提阴影、加点暖 = hi- sh+ warm+
先降噪，再提亮暗部 = denoise+ sh+
降对比，抬黑位，偏绿一点 = contrast- black+ tint-
饱和低一点，但天空要蓝 = sat- sky_C>=
冷一点但肤色保持暖 = warm- skin_b>=
加暗角加颗粒，颜色不动 = vignette- grain+ sat~ warm~
亮一些，颜色和色温都别动 = bright+ sat[-8,8] warm~
通透一点再暖一点 = contrast+|detail+|black- warm+
朦胧一点，偏粉一点 = contrast-|clarity-|black+ tint+
脸白一点，别发红 = skin_L+ skin_a<=
暗部冷一点，亮部保持 = sh_warm- hi_warm~
去黄，提亮 = warm- bright+
洋红少一点，亮一点 = tint- bright+
# 否定
别这么暗 = bright+
不要太鲜艳 = sat-
不想要那么冷 = warm+
别那么绿 = green_C-|tint+
不要这么柔 = detail+|contrast+
别这么灰 = contrast+|black-|sat+|detail+
去掉暗角，不要四周黑 = vignette+
不要噪点 = denoise+
不用那么清晰 = detail-
反差别这么大 = contrast-
不想要冷冰冰的色调 = warm+
高光别那么刺 = hi-
阴影不要那么黑 = sh+|black+
皮肤别那么红 = skin_a-|skin_C-
别让天空那么淡 = sky_C+|hi-
颜色别太素 = sat+
清新一点，但别偏冷 = warm>=
复古，不要褪色发灰 = warm+|sat- black<=
电影感，但不要暗角 = vignette>= hi_warm+|sh_warm-|hi-|contrast+
港风，但别偏绿 = sat+|warm+|contrast+ sh_tint>=
胶片感，但别偏黄 = black+|grain+ warm<=
日系，但不要偏青 = bright+ warm>=
高调，但别过曝 = bright+ hi[-40,6]
黑白，但别太硬 = sat-- contrast<=
赛博朋克，但别太紫 = warm- tint[-20,6]
夜景的感觉，但是别偏蓝 = warm>=
春天的感觉，但别太艳 = sat<= bright>=|warm>=|green_C+
# 风格
清透日杂风 = bright+ contrast<=
老港片的浓郁色调 = sat+|warm+|contrast+
青橙大片 = hi_warm+ sh_warm-
柯达胶卷的感觉 = warm+|grain+|black+
高级灰 = sat-
霓虹夜色 = warm-|tint+ sat>=
黑白纪实 = sat-- contrast+
老电影画面 = sat-|grain+|black+|warm+
奶白高调 = bright+ contrast<=
暗调静物 = bright-
北欧极简冷淡 = sat- warm<=
雪景干净透亮 = bright+
金秋暖调 = warm+
落日金色 = warm+|hi_warm+
哑光质感 = black+
奶茶色 = warm+ contrast<=|sat-
千禧年 CCD 感 = contrast+|sat+|grain+|hi+|bright+
宝丽来 = black+|contrast-|warm+|sat-
美食广告 = warm+|sat+
毕业季清新 = bright+
民国老照片 = sat-
工业冷峻风 = warm- contrast>=
糖果色 = sat+ bright>=
低饱和文艺 = sat-
# 意境
像清晨第一口冷空气 = warm-
炉火边的夜晚 = warm+
刚晒过的被子 = warm+ bright>=
深海里 = warm-
像沙尘暴来了 = warm+ sat<=|contrast-
看着很心碎 = sat- warm<=
喜气洋洋 = sat+ warm>=
压抑得喘不过气 = bright-
轻松愉快 = bright+|sat+
紧张刺激的氛围 = contrast+|bright-
很有年代的全家福 = sat-|warm+|black+|grain+
月光洒下来 = warm-
烛光晚餐 = warm+
荧光灯下的办公室 = warm<= tint<=|sat-|warm-
薄荷味的 = warm-|tint-
像蜂蜜一样 = warm+
阴雨连绵的下午 = warm<= sat-|bright-
盛夏正午的大太阳 = bright+|contrast+
极光下 = warm-|tint-
像褪色的明信片 = sat-|black+|contrast-
干净清冷的科技感 = warm- sat<=
末班地铁的疲惫感 = sat-|bright-|warm-
婚礼上幸福的感觉 = bright+|warm+ warm>=
像铅笔素描 = sat--
午夜的停车场 = bright- warm<=
童话绘本 = sat+|bright+
像隔着毛玻璃 = contrast-|clarity-
火山爆发 = warm+|sat+ contrast>=
老茶馆 = warm+
巷子里的旧时光 = warm+|sat-|black+
冰川 = warm-
像刚洗过一样干净 = bright+|contrast+|black-
凄凉 = sat- warm<=
燃起来的热血感 = contrast+ sat>=
葬礼一样肃穆 = sat-
海盐味的蓝 = warm-|sky_C+
桃花开的季节 = tint+|bright+|sat+
废弃工厂 = sat-|contrast+|bright-
# 局部
把人像提亮，背景不变 = LOCAL
只让天空暗下来 = LOCAL
把狗狗的毛调亮点，其它不变 = LOCAL
把地上的垃圾去掉 = LOCAL
背景换成海边 = LOCAL
左边那盏灯调暗 = LOCAL
只把口红颜色变深 = LOCAL
让后面的人模糊掉 = LOCAL
把车的颜色换成红色 = LOCAL
抹掉那根电线 = LOCAL
主体清楚点，背景糊一点 = LOCAL
只提亮她的脸 = LOCAL
右边的树单独变绿一点 = LOCAL
把招牌上的字去掉 = LOCAL
给背景加点蓝，人别动 = LOCAL
把黑眼圈淡化 = LOCAL
# 非调色
怎么裁剪成 1:1 = NONE
图层面板不见了 = NONE
撤销是哪个键 = NONE
软件卡住了怎么办 = NONE
怎么批量改名 = NONE
能不能给照片加星标 = NONE
视频能不能剪 = NONE
帮我算 12 乘 8 = NONE
你好呀 = NONE
讲个笑话 = NONE
怎么备份我的照片 = NONE
文字工具在哪里 = NONE
怎么识别图片里的字 = NONE
谢谢 = NONE
在哪看照片的拍摄参数 = NONE
明天会下雨吗 = NONE
我今天心情不好 = NONE
"""
