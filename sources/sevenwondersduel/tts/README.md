# TTS source material (FB-0341)

Real card art for the 7 Wonders Duel Mini App, taken from the
Tabletop Simulator Steam Workshop mod
"[Scripted + Auto Score] 7 Wonders Duel + Pantheon + Agora +
(Automated) Solo Mode":
https://steamcommunity.com/sharedfiles/filedetails/?id=2115173088

The mod save (`workshop-2115173088-save.bin`, BSON, fetched via
the Steam Web API GetPublishedFileDetails file_url
https://cdn.steamusercontent.com/ugc/1734468995578922701/4E7148B5A7C04B1A452424BFA7EE161C8A1B7D4E/)
names every card (Nickname + CardID), so each engine id in
sevenwondersduel.py maps to a named cell of a face sheet.
`build_assets.py` slices the sheets below into the webp sprite
sheets in assets/sevenwondersduel/images/ and prints a contact
sheet per category for visual verification.  The mod's solo /
leader decks (595-597) are not used.  Note the mod's Age card
backs are rotated against its decks; build_assets.py assigns
backs by the printed numeral (I/II/III).

Original sheets / token textures (cloud-3.steamusercontent.com
URLs as stored in the mod; fetched via the
steamusercontent-a.akamaihd.net mirror of the same path):

- `sheets/age2-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451959694/6ADB083E98555951C34CCE88A37386B0ACE89E16/ (grid 10x7)
- `sheets/age2-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451959902/0F4F0C0CC809E95A8244DB6F8C675FBF72E06C62/
- `sheets/age3-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451960129/11A0E5FFA17C15F1AB40330B61871B4113010AE6/ (grid 10x7)
- `sheets/age3-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451960254/B2FEEEE2647C86F3EDF1E26C77F16389394A7C9D/
- `sheets/guilds-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451960646/FE9035F50AF783805BECF163F195E77D6DEDFC0C/ (grid 10x7)
- `sheets/guilds-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451960828/9D6D2137C65D0A273338FEA3A21A038539CAF7D5/
- `sheets/age1-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451960996/136D4251A70A68AB8E7D53917CC6C8A9954295A6/ (grid 10x7)
- `sheets/age1-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451961124/171C1514B9BD3210F268B83106A5C3D27B2DD3D0/
- `sheets/grand-temples-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432456345897/F52E73D0227C38CEEB633498CDE0BF0ADD54E989/ (grid 10x7)
- `sheets/grand-temples-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432456363305/F8810B71E3D3B8CF2DF4F6AC4A4367DE6978BC6F/
- `sheets/divinities-egyptian-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563720481038328/BAA36EA5A2D32FF3BFD950541374AE42AF8714F7/ (grid 10x7)
- `sheets/divinities-egyptian-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563720481038457/76DAC5861321439505CAE3A9A2A15DA37604E670/
- `sheets/divinities-phoenician-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587904973143/91B49799C72B22B7424EA0DCBA4DD66A903326DA/ (grid 10x7)
- `sheets/divinities-phoenician-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587904973613/53CCD0219B8DE293E597592030B1E40DA1ADE422/
- `sheets/gate-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905016709/056CB79A42CF5368A666A7FD2C1446B6F1F3A2EF/ (grid 1x1)
- `sheets/gate-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905017071/CA8C742282BCDE6987CA237BEE24016AFAFB8A2D/
- `sheets/wonders-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451961259/6DF1AC5508E39C2D4DAC537EACDD478D0CE46C79/ (grid 10x7)
- `sheets/wonders-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451961397/A2A1DFC46B6247F07C06699222039DF5B0A267D8/
- `sheets/wonders-pantheon-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905737276/1C05D5B4CDFFEF366505D97953077A4C99C3A901/ (grid 10x7)
- `sheets/divinities-greek-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905021108/74B15D8F31DE8288D85B3F2AA2F2E070D2FD9972/ (grid 10x7)
- `sheets/divinities-greek-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905021395/83A079A5B9ED93B6877B9D283F10EA0C8F97A8BC/
- `sheets/divinities-mesopotamian-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905023910/0B745C7C0673BC137E81794315A0A5389DA0A1D8/ (grid 10x7)
- `sheets/divinities-mesopotamian-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905024435/6E47409EDB675C7B7D7446F9EE9B3BBA8EF9C330/
- `sheets/divinities-roman-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905025438/F6CE5D5E1C5C27E0C97DC5860D01EF5621E932C4/ (grid 10x7)
- `sheets/divinities-roman-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905025718/DD0C7A25C266BD5FE7ADB26649699B803932B5D6/
- `sheets/senator-conspirator-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810966999042113/24F1734C911384F20CF9151A3DA2C57336C995D3/ (grid 1x1)
- `sheets/senator-conspirator-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810966999042207/BAEF3CA5C114946D76E9307B21EB77DB3CC353BB/
- `sheets/senator-politician-middle-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810966999042292/6CDACC6853DBBC179C13F6E424F9C469EAA5DA86/ (grid 1x1)
- `sheets/senator-politician-right-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810966999042388/1691354F2F7C47B18A68400CDA8B30590DF88338/ (grid 1x1)
- `sheets/senator-politician-left-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810966999042475/C85C59B13227CE46D77757395F06468BD376DEFE/ (grid 1x1)
- `sheets/conspiracies-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1745728316685417533/96B1F4B134667EE3BD535EDE4F59B5013F111794/ (grid 6x3)
- `sheets/conspiracies-back.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786804255/EA0F743F02D3B62E9CCB0C1C4E46981AAF3A999E/
- `sheets/wonder-curia-julia-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786808877/58DED82AF4F0D1F112FFEB7BA3ECFBA580DA69A4/ (grid 1x1)
- `sheets/wonder-knossos-face.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786809249/B15BE4480252E04DEA029BEDB491CD681371984A/ (grid 1x1)
- `tokens/progress-law.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958118/763DD2F7D805BA3338FE8B6F44E447D70435CB5E/
- `tokens/progress-masonry.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958838/FBA8FBB06D24AA544B80E6DBF66173E3984B7640/
- `tokens/progress-mathematics.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958339/FBB1C1628414DA298A34F4EADAA4317A443DBC1A/
- `tokens/progress-strategy.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958736/6FBC95195B6CEF0F1245314117985ABD628C7600/
- `tokens/progress-philosophy.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958237/13FF596D6086B9422B1FC6F49D95F0DB80D5AA5D/
- `tokens/progress-economy.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958536/DC2E540C4E41592040860642161039691724C473/
- `tokens/progress-urbanism.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451957976/704EB65E0973C0B1C4F7148A2F65BEED58CA74BC/
- `tokens/progress-agriculture.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958636/EBCCA96E6196C0A000C77B20EF3F3E8B3DE9FA5D/
- `tokens/progress-theology.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958451/470A19C4D09E1A1F1060FDE9D00E620287A67F1E/
- `tokens/progress-architecture.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432451958976/24911ECBA33249F70CE3F5BF4D1A6C4A4971A62C/
- `tokens/progress-poliorcetics.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905602200/42E1C28624548FFE898D47B75D97BA3FCA75F512/
- `tokens/progress-engineering.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905600434/26B41AB33EF3DBF7358A8067445E8583BF334662/
- `tokens/progress-mysticism.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905608807/72CFE1504974FA04AB899B22FE4A38397BA854FC/
- `tokens/offering-0.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905620504/DDBCC8136F5B2DACF6938BA9EDE7F0879429BB9A/
- `tokens/offering-1.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905618449/ED4724991C09A2CD0E1FAB2188606C82120FED23/
- `tokens/offering-2.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563587905622878/6FB56EEB0A0454ABAADEF8F128D10298690EA984/
- `tokens/mythology-0.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452076026/5CAB141653A2AB079422FF5B093C66E6893D34E2/
- `tokens/mythology-1.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452068785/F5C7B7C5035A7B0D9869E470BAF4DD782D33979C/
- `tokens/mythology-2.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452077915/7949677F03BCFFAD459CA28B36C36AED5CF5F16F/
- `tokens/mythology-3.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452076964/03A1BE7079430581E3205012646488C65361C85B/
- `tokens/mythology-4.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452077915/7949677F03BCFFAD459CA28B36C36AED5CF5F16F/
- `tokens/mythology-5.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452075242/55D0232A78F554A55E3FDFC4ED0135D58ECB2A6F/
- `tokens/mythology-6.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452076964/03A1BE7079430581E3205012646488C65361C85B/
- `tokens/mythology-7.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452076026/5CAB141653A2AB079422FF5B093C66E6893D34E2/
- `tokens/mythology-8.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452075242/55D0232A78F554A55E3FDFC4ED0135D58ECB2A6F/
- `tokens/mythology-9.jpg` — http://cloud-3.steamusercontent.com/ugc/1011563432452068785/F5C7B7C5035A7B0D9869E470BAF4DD782D33979C/
- `tokens/decree-0.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789541/5E590CB99807AA75605D27905CB0FA363E83E19F/
- `tokens/decree-1.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789659/72E272545CB5F443D2D1FFC90FA2D16B608E57E8/
- `tokens/decree-2.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789719/5E05C2AC36EFFA9B95777A5F3EF96CF8CF065A89/
- `tokens/decree-3.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789793/3A6B8DA8F3A908372225247A02B1BF734220422F/
- `tokens/decree-4.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789869/6C24C4A39F098763E6A253851C0E40C2DCEFF9EA/
- `tokens/decree-5.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790026/BF6ABCA533AC92AAC9ECC309AADF0D18C2B574F8/
- `tokens/decree-6.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790090/1A5268C0BD6496D119B7CCBC12F0EC45BBE54CF8/
- `tokens/decree-7.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790161/F578F70DC244A27D6C6D837F37DEC2D428E208A1/
- `tokens/decree-8.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790237/BF9010E5D43B7D4083F80940AD243AE470A7C9B9/
- `tokens/decree-9.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790299/0E977340CABB4083F5CC80A7FA222ACE53467D0B/
- `tokens/decree-10.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790374/ACEDB30DEFADBEAA2EA238342F43EF9C8341D0AF/
- `tokens/decree-11.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790453/7F66B30E471E7BC314D0A63D2D3267125E7D8C2C/
- `tokens/decree-12.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790528/660DB0D99F175334F2B70F7DE773FF4DA87FA019/
- `tokens/decree-13.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786790609/A9180DD582D3D9B74C48462383787FE72E0AF735/
- `tokens/decree-14.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789939/4D8DB5BBDFA840D313EC81FDE460EFB5DB04C634/
- `tokens/decree-15.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815786789462/20E042FAE059C9569CAD2E0662915F0F2236541E/
- `tokens/progress-corruption.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815787103072/03650970440303BD2480228BA4E1A7369772C032/
- `tokens/progress-organized_crime.jpg` — http://cloud-3.steamusercontent.com/ugc/1755810815787103414/F21AE029B10D173BA091FC610F0D287AB3EA0204/
