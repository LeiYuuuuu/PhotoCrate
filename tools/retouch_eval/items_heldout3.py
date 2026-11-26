"""第三套留出题：2026-11-26 由没看过训练数据程序的人独立编写，最后评分之前不看逐题结果。写法和 items.py 一样，不能拿去训练。"""
RAW = """
# 直白
把这张照片调亮一些吧 = bright+
画面压暗一点 = bright-
对比度往上加 = contrast+
降低一下对比度 = contrast-
整体色调偏暖一些 = warm+
色温往冷的方向调 = warm-
把颜色调得更饱满 = sat+
饱和度往下降 = sat-
高光降一降 = hi-
把阴影提起来 = sh+
黑色压深一些 = black-|sh-
清晰度加一点 = detail+
做一下降噪处理 = denoise+
加上颗粒感 = grain+
加一圈暗角 = vignette-
把四周的暗角去除 = vignette+
调成黑白的 = sat--
把天空的蓝色加深 = sky_C+|sky_L-
树和草的绿色鲜一点 = green_C+
肤色调白一些 = skin_L+
# 抱怨
女儿在台上跳舞，拍出来黑黢黢一片 = bright+|sh+
傍晚在阳台拍的月季，整张发闷发暗 = bright+|sh+
这张是不是欠曝了？ = bright+
屋里窗帘没拉开拍的，昏昏沉沉的 = bright+|sh+
中午在沙滩上拍的，白花花一片，啥都看不清 = bright-|hi-
曝光过头了吧，人都快亮没了 = bright-|hi-
拍珠宝柜台，玻璃反光那块全是白的 = hi-
天上的云跟棉花糖糊成一坨，看不出一朵一朵的 = hi-
新买的白球鞋，鞋面上一点纹路都看不出 = hi-|bright-
楼道里的台阶，暗的那头一团墨 = sh+|black+|bright+
爸爸那件黑皮夹克，拍出来就是块黑布 = sh+|black+|bright+
山脚下那片林子全黑了，跟没东西一样 = sh+|black+|bright+
正午拍的古镇，亮的太亮暗的太暗，看着累 = contrast-|hi-|sh+
这反差硬得跟刀切出来似的 = contrast-|sh+|hi-
隔着车窗拍的雪山，雾蒙蒙的看不出棱角 = contrast+|black-|detail+
整张都是灰调子，找不到一处真正的黑 = black-|contrast+
软塌塌的，一点立体感都没有 = contrast+|detail+|black-
雾霾天拍的高楼，像蒙了块纱布 = contrast+|black-|detail+
老家客厅那盏灯一照，全家福黄得像旧报纸 = warm-
白瓷碗怎么拍成奶黄色了 = warm-
阴天在海边拍的，人和沙子都蓝幽幽的 = warm+
早上五点拍的，屋里什么东西都透着股蓝 = warm+
地铁站里拍的，墙和人都带着点绿 = tint+
绿窗帘透进来的光，把人照得像生了病 = tint+|skin_a+
粉色灯带一打，白墙全成了紫红的 = tint-
这张整体有点发紫，看着怪怪的 = tint-|warm+
小区的三角梅拍得红得发假 = sat-
颜色浓得跟刷了层油漆一样，看着腻 = sat-
那件冲锋衣的蓝艳得扎眼睛 = sat-
秋天的枫叶拍回来跟枯叶差不多，一点不红 = sat+|warm+
花市里五颜六色的，拍出来全褪成一个色了 = sat+
颜色发旧发灰，一点精神头都没有 = sat+|contrast+
孩子的睫毛一根都看不清，糊成一片 = detail+
拍的说明书，字毛毛的，边不利落 = detail+
头发丝锐得一根根像铁丝 = detail-
砖墙的每道缝都锐得发硬，看着刺挠 = detail-
演唱会拍的，脸上全是彩色小点 = denoise+
晚上路灯下拍的，墙上密密麻麻全是噪点 = denoise+
换了个广角镜头，四个角发暗 = vignette+
四边一圈暗暗的，就中间亮，跟打了追光似的 = vignette+
天明明很蓝，拍出来淡得跟白开水一样 = sky_C+|hi-
天空蓝得发紫，假得不行 = sky_C-|sat-|tint-
这天怎么成了灰白色，一点蓝都没有 = sky_C+|hi-|contrast+
盆栽的叶子绿得发荧光，跟塑料的一样 = green_C-|sat-
夏天的树拍得黄不黄绿不绿，像要枯了 = green_C+|green_hue+|sat+
荷叶暗沉沉的，没一点生气 = green_L+|green_C+|bright+|sh+
奶奶的脸色黄得像生了病 = skin_b-
小伙子晒了一整天，脸通红通红的 = skin_a-|skin_C-
我皮肤挺白的，拍出来跟晒了一暑假一样黑 = skin_L+|bright+|sh+
补光灯离太近，脸上惨白一片，鼻子都没了 = hi-|skin_L-|bright-
嘴唇和脸都没颜色，跟大病一场似的 = skin_C+|skin_a+|warm+
脸上灰扑扑的，没光泽 = skin_L+|bright+|skin_C+
舞台的红灯照得人脸像猪肝色 = skin_a-|skin_C-|sat-|skin_L+
整张冷得发青，跟冬天停了暖气似的 = warm+
坐窗边拍的，靠窗那半边脸亮得发白 = hi-|skin_L-|bright-
拍的夜景，楼和天黑成一块，分不清哪是哪 = sh+|black+|bright+
这张水墨山的照片，黑不够黑白不够白 = contrast+|black-|hi+
嗯…肤色是不是太橘了 = skin_b-|skin_C-|skin_a-
怎么一股脏脏的黄绿色，跟隔夜茶似的 = warm-|tint+
噪点多得跟老电视的雪花一样 = denoise+
# 程度
亮度稍微提那么一下下 = bright[1,9]
亮度往上猛加，越亮越好 = bright++
压暗一点点，别多 = bright[-9,-1]
狠狠地压暗，暗到看不太清 = bright--
暖一丝丝就行 = warm[0.8,9]
暖色往死里加 = warm++
稍稍带点冷调就好 = warm[-9,-0.8]
冷色明显一点，要一眼就看得出来 = warm--
饱和度加一丁点 = sat[2,20]
颜色鲜艳到夸张，直接拉满 = sat++
饱和度砍掉一大半 = sat[-95,-40]
颜色稍微收一点点 = sat[-22,-2.5]
对比度加一点点就行 = contrast[1.5,20]
对比度拉到顶 = contrast++
对比度狠狠往下降 = contrast--
刚才提亮过头了，往回收一点 = bright[-9,-1]
上一步暖得太多了，稍微冷回来些 = warm[-9,-0.8]
饱和刚才加猛了，退一点 = sat[-22,-2.5]
阴影稍微提一点点 = sh[1.2,12]
高光狠狠压下去 = hi--
暗角加重，越黑越好 = vignette[-100,-28]
颗粒加一点点，不要太明显 = grain[4,28]
锐化稍微来一点 = detail[5,45]
曝光加一档 = bright++
降噪拉满 = denoise[50,100]
# 复合
给孩子拍的这张亮一些，衣服颜色也鲜一些 = bright+ sat+
夜景压暗一点，灯光再暖一点 = bright- warm+|hi_warm+
冷一点，再加点反差 = warm- contrast+
去掉黄色，再把暗处提亮 = warm- sh+
高光往下压，天空颜色加深 = hi- sky_C+|sky_L-
降噪，提亮，再加点暖色 = denoise+ bright+ warm+
降低饱和、加颗粒、四周压暗 = sat- grain+ vignette-
对比加强，但脸别变黑 = contrast+ skin_L>=
提亮暗部，但别让照片发灰 = sh+ black<=|contrast>=|detail+
皮肤粉嫩一点，背景的绿别动 = skin_a+|skin_C+ green_C[-10,10]
日系清新，但别冷冰冰的 = bright+ warm>=
复古胶片感，可是人脸不要发黄 = black+|grain+|sat-|warm+ skin_b<=
电影感的青橙色，但是皮肤别发青 = hi_warm+|sh_warm- skin_b>=
黑白，再提亮一点，颗粒别加 = sat-- bright+ grain<=
颜色淡一点、高光压一点、加点暗角 = sat- hi- vignette-
天要蓝，草要绿，人别变色 = sky_C+ green_C+ skin_C[-10,10]
去灰、提饱和、再把高光收一点 = contrast+|black-|detail+ sat+ hi-
噪点去掉，但头发丝要清楚 = denoise+ detail>=
拍的火锅，颜色鲜一点暖一点，但别太亮 = sat+ warm+ bright<=
雪景提亮，顺便把发蓝去掉 = bright+ warm+
港风，但颜色别太浓 = warm+|sh_tint-|contrast+ sat<=
婚纱照要奶油白那种，但不能过曝 = bright+ contrast<= hi[-40,6]
冷调，阴影偏青，再加点颗粒 = warm- sh_warm- grain+
压高光，提阴影，饱和度减一点 = hi- sh+ sat-
暗角去掉，饱和度别动，再锐利点 = vignette+ sat[-8,8] detail+
偏粉一点，暗角加一点，亮度不变 = tint+ vignette- bright~
夕阳那张暖色加重，暗部别死黑 = warm+|hi_warm+ black>=|sh>=
美食图：亮一点，饱和加一点，再锐一点 = bright+ sat+ detail+
先把绿色偏色去掉，再稍微提亮 = tint+ bright+
黑白照，暗角加重，对比别太大 = sat-- vignette- contrast<=
低饱和，偏冷，压暗一点 = sat- warm- bright-
小清新，可是绿植别变淡 = bright+ green_C>=
暖黄的老灯光感，但别太暗 = warm+ bright>=
提亮，降低对比，偏一点品红 = bright+ contrast- tint+
夜景降噪，压一压高光，再蓝一点 = denoise+ hi- warm-
# 否定
我不想要这种暗黄的感觉 = warm-
能不能别这么刺眼 = bright-|hi-|contrast-
别让照片看着脏兮兮的 = contrast+|black-|sat+|detail+
人脸不要那么暗 = skin_L+|sh+|bright+
天不要灰突突的 = sky_C+|hi-|contrast+
颜色别那么冲 = sat-
不想要模模糊糊的 = detail+
别磨得这么光，留点皮肤纹理 = detail+|grain+
暗处那些杂色点不要 = denoise+
白墙别发青 = warm+|tint+
不要四个角黑黑的 = vignette+
复古感要有，但别一股霉味发绿 = warm+|sat-|black+|grain+ tint>=
别这么亮，要有夜里的感觉 = bright-
脸别红得跟过敏一样 = skin_a-|skin_C-
别让我看着那么黑那么土 = skin_L+|bright+|sh+
别搞得蓝幽幽的 = warm+
边缘那股硬劲儿不要 = detail-|contrast-
韩系，但别让皮肤发灰 = bright+ skin_C>=
暗调风，但别黑到看不见脸 = bright- skin_L>=|sh>=
冷一点，可别冷到发紫 = warm- tint<=
加对比的时候，暗的地方别黑死 = contrast+ black>=|sh>=
人脸别绿 = skin_a+|tint+
白裙子别亮成一片 = hi-|bright-
不要这么暗淡，也不要艳俗 = bright+|contrast+|sat+ sat[-15,30]
别让雪看起来又蓝又灰 = warm+ bright+|hi+|contrast+
# 风格
黑色电影那种调子 = sat-- contrast+
LOMO 风 = vignette- sat+|contrast+
韦斯·安德森的配色 = warm+|tint+|sat+
正片负冲 = sat+|contrast+
lo-fi 低保真 = grain+|contrast-|black+|sat-
印象派那种朦朦胧胧的画 = contrast-|detail-|black+
哥特风 = bright-
热带度假风 = sat+|warm+
Velvia 那种浓艳风光片 = sat+
清冷感人像 = warm-
银盐黑白 = sat--
侘寂风 = sat-
极简纯白风 = bright+ sat<=
乡村田园风 = warm+|green_C+
焦糖色调 = warm+
黑客帝国那种绿 = tint-
雾面低对比风 = contrast-
香槟金色调 = warm+
八十年代迪斯科 = sat+|tint+|warm+|contrast+
日漫赛璐璐风 = sat+|contrast+
# 意境
刚下过雪的早上，空气冷冽 = warm-
发烧时迷迷糊糊的感觉 = contrast-|detail-|black+
晒谷场上金黄的秋收 = warm+ sat>=
冰镇汽水那样透心凉 = warm-
医院走廊的冷清 = warm-|sat- warm<=
北极圈的永夜 = warm- bright<=
刚出炉的面包香 = warm+
薰衣草田里的紫色梦 = tint+|warm-|sat+
像潜到水底往上看 = warm-|tint-
像印在旧报纸上的 = sat-
风雪夜里赶路回家 = warm-
朝气蓬勃的开学第一天 = bright+|sat+
像战争片里硝烟弥漫的战场 = sat-
端午赛龙舟那股热闹劲 = sat+|contrast+|warm+
冬天屋里开着暖气喝热茶 = warm+
下午犯困那种懒洋洋 = contrast-|warm+|sat-
雨天站在公交站等车 = warm<= sat-|bright-|warm-|contrast-
青春叛逆的躁动 = contrast+|sat+|grain+
海边篝火晚会 = warm+
甜甜的草莓蛋糕 = tint+|sat+|bright+
冷冰冰的不锈钢厨房 = warm-|sat- warm<=
草原上骑马的辽阔 = sky_C+|bright+|contrast+|green_C+
失恋那晚下着雨 = sat-|bright- warm<=
周末睡到自然醒的早晨 = bright+|contrast-|warm+
高考结束的那个夏天 = bright+|sat+|warm+
江南烟雨 = contrast-|sat-|black+
戈壁滩的苍凉 = sat-|warm+
冬天晒太阳的暖洋洋 = warm+
早春刚冒出来的嫩芽 = green_C+|bright+|green_L+
洗完热水澡，镜子上全是雾气 = contrast-|black+|detail-
# 局部
把我老公P瘦一点 = LOCAL
只把天上的月亮调亮 = LOCAL
帮我把双下巴去掉 = LOCAL
墙上那块污渍擦掉 = LOCAL
只让前面那盘菜颜色鲜一点，桌布别变 = LOCAL
把照片里的前男友抹掉 = LOCAL
右下角那个人的脸太暗了，单独提一下 = LOCAL
头发染成栗色 = LOCAL
把阴天换成蓝天白云 = LOCAL
远处的山加点蓝，近处不动 = LOCAL
把脸上的油光压掉 = LOCAL
只让灯笼更红 = LOCAL
衣服上的褶子抚平 = LOCAL
# 非调色
怎么设成电脑桌面壁纸 = NONE
能不能按人名搜照片 = NONE
我想把照片发给我女儿，怎么弄 = NONE
软件怎么更新到最新版 = NONE
怎么把界面上的字调大一点 = NONE
这张照片多大，几兆 = NONE
给我推荐一款相机 = NONE
怎么把视频转成动图 = NONE
收藏夹在哪儿 = NONE
我的照片会不会被传到网上 = NONE
明天几点日出 = NONE
这几张帮我按拍摄时间排一下 = NONE
"""
