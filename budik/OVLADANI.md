# Budík: ovládání tlačítky

Budík má dva budíky. Každý má čas a volbu dnů: `1-5` pracovní dny, `6-7` víkend, `1-7` každý den, `OncE` jednou. Budík `OncE` zazvoní v nejbližší nastavený čas a sám se vypne, snooze funguje normálně. Čas se bere z internetu, do první synchronizace budík nezvoní.

## Co ukazuje displej a kontrolky

| Displej | Význam |
|---|---|
| čas, dvojtečka bliká 1× za sekundu | čas v pořádku |
| čas, dvojtečka bliká 2× za sekundu | čas se přes 24 hodin nesynchronizoval |
| `----` | čas zatím není známý |
| ` 1°C`, `-12°` | venkovní teplota, svítí přitom kontrolka BAT |
| `--°C` | venkovní teplota není známá |

| Kontrolka ALARM 1 / ALARM 2 | Význam |
|---|---|
| nesvítí | budík vypnutý |
| svítí | budík zapnutý |
| bliká pomalu | budík je ve snooze |
| bliká rychle | budík zvoní, nastavuje se, nebo displej právě ukazuje jeho čas |

Jas displeje a kontrolek se řídí okolním světlem: ve tmě svítí slabě, jinak naplno. Při zvonění svítí vždy naplno.

## Běžný provoz

| Tlačítko | Krátký stisk | Podržení (1 s) |
|---|---|---|
| ALARM 1 | zapne nebo vypne budík 1, po zapnutí ukáže na 3 s jeho čas | nastavení budíku 1 |
| ALARM 2 | zapne nebo vypne budík 2, po zapnutí ukáže na 3 s jeho čas | nastavení budíku 2 |
| MEM/SET | ukáže na 3 s nejbližší budík a jeho kontrolka bliká, bez budíku `----` | ukáže, před kolika hodinami a minutami se naposledy synchronizoval čas |
| RADIO | zkušební přehrání a nastavení hlasitosti | |
| SNOOZE (lišta) | ukáže na 5 s venkovní teplotu, další stisk vrátí čas | |
| BACKWARD (−) | zavře žaluzie | sjede žaluzie dolů |
| FORWARD (+) | otevře žaluzie | vyjede žaluzie nahoru |

## Nastavení budíku

1. Podrž **ALARM 1** nebo **ALARM 2**. Displej ukáže čas budíku a jeho kontrolka rychle bliká.
2. **BACKWARD** přidává hodiny, **FORWARD** minuty. Při podržení se hodnota mění sama a po chvíli rychleji. Po 23 hodinách následuje 0, po 59 minutách 0.
3. Stiskni znovu **ALARM**. Displej ukáže volbu dnů.
4. **BACKWARD** a **FORWARD** přepínají `1-5`, `6-7`, `1-7` a `OncE`.
5. Stiskni **ALARM**. Budík se uloží a zapne.

**RADIO** nastavení kdykoli zruší bez uložení. Bez stisku tlačítka se nastavení po 30 s zruší samo. Když během nastavení nebo přehrávání začne zvonit budík, nastavení se zruší a přehrávání skončí.

## Hlasitost

1. Stiskni **RADIO**. Začne hrát skladba budíku 1 s plynulým náběhem a displej ukazuje hlasitost v procentech. Další stisk **RADIO** přepne na skladbu budíku 2, třetí přehrávání ukončí.
2. **ALARM 1** hlasitost snižuje, **ALARM 2** zvyšuje, po 10 %. Nejnižší je 10 %.
3. Bez stisku zahraje skladbu 1, po ní skladbu 2 a pak skončí samo.

Hlasitost je společná pro oba budíky a uloží se.

## Když budík zvoní

Zvonění začne potichu a během 10 s zesílí. Displej při zvonění i ve snooze střídá 5 s čas a 2 s venkovní teplotu.

| Tlačítko | Co udělá |
|---|---|
| **SNOOZE (lišta)** | ztiší budík, za 5 minut zazvoní znovu |
| **ALARM 1** nebo **ALARM 2** | vypne budík až do příště, funguje i během snooze |

Když se zvonění nevypne, skončí samo, jakmile skladba jednou dohraje. Budík zůstává zapnutý a zazvoní znovu v další zvolený den.

## Uložení

Budíky a hlasitost zůstanou zachované i po výpadku napájení.
