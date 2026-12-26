# -*- coding: utf-8 -*-
# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu guides: title, description and HTML body per language.

A [[token]] is filled by wakfu_guide_tables from the game data and the solver's own functions."""

from chardata import wakfu_guide_tables

ORDER = ['wakfu-optimizer', 'wakfu-enchantment', 'wakfu-aptitudes']

GUIDES = {
    'wakfu-optimizer': {
        'published': '2026-12-21',
        'i18n': {
            'en': {
                'slug': 'how-the-wakfu-optimizer-works',
                'title': 'How the Wakfu optimizer works',
                'desc': 'What the Wakfu optimizer needs from you, how it counts a hit, how much each role weighs life or heals, and what it leaves out. Every number comes from the site itself.',
                'lead': 'You give a class, a level, your elements and a role, and the optimizer picks the gear. Here is what it counts, with real numbers, so you know when to trust a result and when to change what you asked.',
                'body': '''
<h2>What you tell it</h2>
<p><a href="[[link:setup]]">"Create a build"</a> on <a href="[[link:home]]">the Wakfu page</a> opens everything the optimizer asks for, from top to bottom:</p>
<ol>
<li><strong>Your character.</strong> The class decides which spells your damage comes from. The level decides which items, runes, passives and characteristic points you can use.</li>
<li><strong>Role.</strong> Damage, tank, healing, support, positioning, hindrance or mule. For damage, also say where you hit from (melee, distance or both ranges) and what you hit (a single target or an area).</li>
<li><strong>Elements,</strong> one to four, none for a mule. There is no default: the optimizer never guesses an element for you. It looks for the strongest turn using damage spells from your chosen elements. It may favour just one.</li>
<li><strong>Your fights.</strong> Monsters or players, and the MP you spend walking each turn.</li>
<li><strong>Budget.</strong> "Accessible" leaves out relic and epic items unless you lock them, and keeps the runes low. "Realistic" allows both and stops below the dearest runes. "Maximum" sets no limit.</li>
<li><strong>The rest is optional.</strong> "Equipment" lets you choose the rarities and lock or forbid an item. "Minimums" holds the values you refuse to go under. "More options" covers runes, sublimations, passives, pet, mount and characteristic points.</li>
</ol>
<p>If you are new, start simple: a damage role, the range your class usually plays at, one element and the budget closest to yours. Press "Create my build". You can change all of it later.</p>

<h2>What comes back</h2>
<p>A full set of gear, pet and mount included, the runes for its sockets, the sublimations, the characteristic points and the passives. They are chosen together, because they depend on each other: a point of critical hit is not worth the same on two different sets.</p>
<p>Some rules are never broken, whatever it would earn you:</p>
<ul>
<li>one [[rarity:5]] item and one [[rarity:7]] item at most, apart from the few pieces the game's data leaves out of that limit, and nothing in the second hand with a two-handed weapon;</li>
<li>every item condition, class and level is respected;</li>
<li>out of combat, AP stop at [[cap:AP]], MP at [[cap:MP]] and WP at [[cap:WP]];</li>
<li>gear never takes your MP or WP below those of a bare character, and a distance build never ends with negative range;</li>
<li>items of the "[[rarity:0]]" rarity are left out unless you allow them.</li>
</ul>

<h2>How one hit is counted</h2>
<p>Each point of mastery adds [[points:mastery_percent_per_point]] to the base damage of a spell. The masteries that apply simply add up: the elemental one, plus the melee one if your target is within [[rule:melee_mastery_up_to_cells]] cells, or the distance one if it is further. Take a spell with [[example:base]] base damage and a character with [[example:mastery]] mastery:</p>
[[table:hit]]
<p>A critical hit multiplies the base damage by [[rule:critical_multiplier]]. Critical mastery only joins in on that hit, and never on the others. A hit from the side adds [[bonus:side_hit_multiplier]], a hit from behind [[bonus:rear_hit_multiplier]].</p>

<h2>Mastery, critical hits or critical mastery?</h2>
<p>This is the question that comes back on every item. Same spell, same [[example:mastery]] mastery, and [[example:critical_mastery]] critical mastery. The last three columns say what an average hit gains if you add a little of each:</p>
[[table:critical]]
<p>Find your own critical hit chance on the left and read across. Critical mastery only catches up with ordinary mastery when every hit is critical, and it is worth next to nothing on a build that rarely crits. Look at it once your critical hit chance is already high.</p>

<h2>Damage first, then life</h2>
<p>In a damage role, life counts for [[percent:defense_weight]] of what damage counts. Put differently, the optimizer gives up 1% of damage if it earns at least [[inverse:defense_weight]] of life in exchange. A second rule keeps it honest: the damage of a turn stays within [[percent:damage_floor:pvm]] of the most damaging set the search has come across.</p>
<p>"Life" means effective life here: health points, but also resistance and block. Resistance works in layers. Each 100 points take [[complement:resistance_base]] off what is left of the hit, so the first ones do the most:</p>
[[table:resistance]]
<p>The game stops at [[points:resistance_cap_percent]], which you reach at [[resistance_cap]] resistance. Block is simpler: a blocked hit loses [[complement:block_multiplier]] of its damage.</p>

<h2>What each role looks for</h2>
<p>A role is a list of things that count, each with its weight. Here are the starting weights. A few classes have their own:</p>
[[table:roles]]
<p>Damage stays in every role but the mule. That is our choice: a tank or a healer should still be able to hit.</p>

<h2>What it assumes</h2>
<p>A build tool has to settle questions the game leaves open. These are our answers, and they are choices, not game facts:</p>
<ul>
<li>a spell is cast as often as the game lets you per turn and per target, once when it has a cooldown, and a turn you can repeat spends [[rule:wp_spent_per_turn]] WP;</li>
<li>an area spell reaches [[rule:area_targets]] targets in an area role;</li>
<li>against monsters, [[percent:received_rear_share:pvm]] of the hits you take come from behind and [[percent:received_side_share]] from the side;</li>
<li>your target has no particular resistance or Force of Will: we have no monster stats, so no build is tuned for one boss;</li>
<li>every item gets all the sockets it can have, in the right colors, with the highest runes that its level and your budget allow.</li>
</ul>
<p>The last point matters most. The result is a set to aim for, not the damage you will do the evening you buy the gear.</p>

<h2>Getting a better answer</h2>
<ol>
<li>Look at a first result before you forbid anything. It shows what your class leans towards.</li>
<li>Forbid the items you will never get, lock the pieces you own and want to keep, then press "Search again". The rest adapts to them.</li>
<li>If your spells need a given amount of AP, MP or range, write it in "Minimums". When no set reaches it, you get the closest one found.</li>
<li>Compare two sets on what you play, not on one number: a few percent of damage may be worth less to you than one MP.</li>
</ol>
<p>The search works against a clock. When time runs out you get the best set found so far, which is not a proof that nothing better exists. If a result looks odd, read "What is not counted" below the build: it names the effects left out of the figures.</p>

<p><em>Part of the damage and life formulas is not in the game data we read. Players worked them out, and <a href="[[link:credits]]">the Wakfu credits page</a> says who found what. Next, <a href="[[link:wakfu-enchantment]]">enchantment and sublimations</a>, or <a href="[[link:wakfu-aptitudes]]">where to put your characteristic points</a>.</em></p>
''',
            },
            'fr': {
                'slug': 'optimiseur-wakfu-fonctionnement',
                'title': "Comment fonctionne l'optimiseur Wakfu",
                'desc': "Ce que l'optimiseur Wakfu attend de toi, comment il compte un coup, le poids que chaque rôle accorde à la vie ou aux soins et ce qu'il laisse de côté. Tous les chiffres sont calculés par le site.",
                'lead': "Tu donnes une classe, un niveau, tes éléments et un rôle, et l'optimiseur choisit l'équipement. Voilà ce qu'il compte, chiffres à l'appui, pour savoir quand lui faire confiance et quand changer ta demande.",
                'body': '''
<h2>Ce que tu lui dis</h2>
<p><a href="[[link:setup]]">"Créer un build"</a>, sur <a href="[[link:home]]">la page Wakfu</a>, ouvre tout ce que l'optimiseur te demande, de haut en bas :</p>
<ol>
<li><strong>Ton personnage.</strong> La classe décide des sorts d'où viennent tes dégâts. Le niveau décide des objets, des runes, des passifs et des points d'aptitudes auxquels tu as droit.</li>
<li><strong>Rôle.</strong> Dégâts, tank, soins, soutien, placement, entrave ou mule. Pour les dégâts, dis aussi d'où tu tapes (mêlée, distance ou les deux) et ce que tu tapes (monocible ou zone).</li>
<li><strong>Éléments,</strong> d'un à quatre, aucun pour une mule. Il n'y a pas de choix par défaut : l'optimiseur ne devine jamais ton élément. Il cherche le tour le plus puissant avec les sorts de dégâts de tes éléments. Il peut en privilégier un seul.</li>
<li><strong>Tes combats.</strong> Monstres ou joueurs, et les PM que tu dépenses en marchant à chaque tour.</li>
<li><strong>Budget.</strong> "Accessible" écarte les reliques et les épiques sauf si tu les verrouilles, et garde des runes basses. "Réaliste" permet les deux et s'arrête avant les runes les plus chères. "Maximum" ne met aucune limite.</li>
<li><strong>Le reste est facultatif.</strong> "Équipement" te laisse choisir les raretés et verrouiller ou interdire un objet. "Minimums" sert à fixer les valeurs sous lesquelles tu refuses de descendre. "Plus d'options" regroupe les runes, les sublimations, les passifs, le familier, la monture et tes points d'aptitudes.</li>
</ol>
<p>Si tu débutes, fais simple : un rôle de dégâts, la distance à laquelle ta classe joue d'habitude, un seul élément et le budget le plus proche du tien. Clique sur "Créer mon build". Tu pourras tout changer plus tard.</p>

<h2>Ce que tu reçois</h2>
<p>Un équipement complet, familier et monture compris, les runes à mettre dans les châsses, les sublimations, les points d'aptitudes et les passifs. Tout est choisi en même temps, parce que tout se tient : un point de coup critique n'a pas la même valeur sur deux sets différents.</p>
<p>Certaines règles ne sont jamais enfreintes, même si ça rapporterait gros :</p>
<ul>
<li>un seul objet [[rarity:5]] et un seul objet [[rarity:7]], sauf les quelques pièces que les données du jeu ne comptent pas dans cette limite, et rien en seconde main avec une arme à deux mains ;</li>
<li>les conditions, la classe et le niveau de chaque objet sont respectés ;</li>
<li>hors combat, les PA s'arrêtent à [[cap:AP]], les PM à [[cap:MP]] et les PW à [[cap:WP]] ;</li>
<li>l'équipement ne fait jamais passer tes PM ou tes PW sous ceux d'un personnage nu, et un build à distance ne finit jamais avec une portée négative ;</li>
<li>les objets de rareté "[[rarity:0]]" sont écartés, sauf si tu les autorises.</li>
</ul>

<h2>Comment un coup est compté</h2>
<p>Chaque point de maîtrise ajoute [[points:mastery_percent_per_point]] aux dégâts de base d'un sort. Les maîtrises qui s'appliquent s'additionnent, tout bêtement : l'élémentaire, plus la mêlée si ta cible est à [[rule:melee_mastery_up_to_cells]] cases ou moins, ou la distance si elle est plus loin. Prenons un sort à [[example:base]] de dégâts de base et un personnage à [[example:mastery]] de maîtrise :</p>
[[table:hit]]
<p>Un coup critique multiplie les dégâts de base par [[rule:critical_multiplier]]. La maîtrise critique ne s'ajoute que sur ce coup-là, jamais sur les autres. Un coup de côté ajoute [[bonus:side_hit_multiplier]], un coup dans le dos [[bonus:rear_hit_multiplier]].</p>

<h2>Maîtrise, coup critique ou maîtrise critique ?</h2>
<p>La question revient à chaque objet. Même sort, même [[example:mastery]] de maîtrise, et [[example:critical_mastery]] de maîtrise critique. Les trois dernières colonnes disent ce que gagne un coup moyen si tu ajoutes un peu de chaque :</p>
[[table:critical]]
<p>Repère tes chances de coup critique à gauche et lis la ligne. La maîtrise critique ne rattrape la maîtrise ordinaire que lorsque tous tes coups sont critiques, et elle ne vaut presque rien sur un build qui critique rarement. Regarde-la quand tes chances de coup critique sont déjà hautes.</p>

<h2>Les dégâts d'abord, la vie ensuite</h2>
<p>Dans un rôle de dégâts, la vie compte pour [[percent:defense_weight]] de ce que comptent les dégâts. Autrement dit, l'optimiseur lâche 1 % de dégâts s'il y gagne au moins [[inverse:defense_weight]] de vie. Et un garde-fou s'ajoute : les dégâts d'un tour restent à moins de [[percent:damage_floor:pvm]] du set le plus violent croisé pendant la recherche.</p>
<p>Par "vie", il faut comprendre vie effective : les points de vie, mais aussi les résistances et la parade. La résistance fonctionne par couches. Chaque tranche de 100 enlève [[complement:resistance_base]] de ce qui reste du coup, donc ce sont les premières qui se sentent le plus :</p>
[[table:resistance]]
<p>Le jeu s'arrête à [[points:resistance_cap_percent]], ce que tu atteins à [[resistance_cap]] de résistance. La parade est plus simple : un coup paré perd [[complement:block_multiplier]] de ses dégâts.</p>

<h2>Ce que cherche chaque rôle</h2>
<p>Un rôle, c'est une liste de choses qui comptent, chacune avec son poids. Voici les poids de départ. Quelques classes ont les leurs :</p>
[[table:roles]]
<p>Les dégâts restent dans tous les rôles sauf la mule. C'est notre choix : un tank ou un soigneur doit pouvoir taper quand même.</p>

<h2>Ce qu'il suppose</h2>
<p>Un outil de build doit trancher des questions que le jeu laisse ouvertes. Voici nos réponses. Ce sont des choix, pas des vérités du jeu :</p>
<ul>
<li>un sort est lancé autant de fois que le jeu le permet par tour et par cible, une seule fois s'il a une recharge, et un tour que tu peux répéter dépense [[rule:wp_spent_per_turn]] PW ;</li>
<li>un sort de zone touche [[rule:area_targets]] cibles dans un rôle de zone ;</li>
<li>contre les monstres, [[percent:received_rear_share:pvm]] des coups que tu prends arrivent dans le dos et [[percent:received_side_share]] de côté ;</li>
<li>ta cible n'a ni résistance ni volonté particulière : on n'a pas les caractéristiques des monstres, donc aucun build n'est réglé pour un boss précis ;</li>
<li>chaque objet a toutes les châsses qu'il peut avoir, de la bonne couleur, avec les runes les plus hautes que permettent son niveau et ton budget.</li>
</ul>
<p>Le dernier point est le plus important. Le résultat est un set à viser, pas les dégâts que tu feras le soir où tu achètes l'équipement.</p>

<h2>Obtenir une meilleure réponse</h2>
<ol>
<li>Regarde un premier résultat avant d'interdire quoi que ce soit. Il montre vers quoi penche ta classe.</li>
<li>Interdis les objets que tu n'auras jamais, verrouille les pièces que tu as déjà et que tu veux garder, puis clique sur "Relancer la recherche". Le reste s'adapte.</li>
<li>Si tes sorts demandent un certain nombre de PA, de PM ou de portée, écris-le dans "Minimums". Quand aucun set n'y arrive, tu reçois le plus proche trouvé.</li>
<li>Compare deux sets sur ce que tu joues, pas sur un seul chiffre : quelques pour cent de dégâts valent peut-être moins pour toi qu'un PM.</li>
</ol>
<p>La recherche tourne contre la montre. Quand le temps est écoulé, tu reçois le meilleur set trouvé jusque-là, ce qui ne prouve pas qu'il n'existe rien de mieux. Si un résultat t'étonne, lis "Ce qui n'est pas compté" sous le build : tu y trouveras les effets laissés hors des chiffres.</p>

<p><em>Une partie des formules de dégâts et de vie n'est pas dans les données du jeu qu'on lit. Des joueurs les ont retrouvées, et <a href="[[link:credits]]">la page des crédits Wakfu</a> dit qui a trouvé quoi. Pour la suite : <a href="[[link:wakfu-enchantment]]">l'enchantement et les sublimations</a>, ou <a href="[[link:wakfu-aptitudes]]">où mettre tes points d'aptitudes</a>.</em></p>
''',
            },
            'es': {
                'slug': 'como-funciona-el-optimizador-de-wakfu',
                'title': 'Cómo funciona el optimizador de Wakfu',
                'desc': 'Qué te pide el optimizador de Wakfu, cómo cuenta un golpe, cuánto pesa la vida o la cura en cada rol y qué deja fuera. Todas las cifras las calcula el propio sitio.',
                'lead': 'Tú das una clase, un nivel, tus elementos y un rol, y el optimizador elige el equipo. Aquí tienes lo que cuenta, con números de verdad, para saber cuándo fiarte del resultado y cuándo cambiar lo que has pedido.',
                'body': '''
<h2>Lo que le dices</h2>
<p><a href="[[link:setup]]">"Crear un build"</a>, en <a href="[[link:home]]">la página de Wakfu</a>, abre todo lo que te pide el optimizador, de arriba abajo:</p>
<ol>
<li><strong>Tu personaje.</strong> La clase decide de qué hechizos salen tus daños. El nivel decide qué objetos, runas, pasivos y puntos de características puedes usar.</li>
<li><strong>Rol.</strong> Daños, tanque, curas, apoyo, posicionamiento, traba o mula. Si es de daños, di también desde dónde pegas (melé, distancia o ambas) y a qué pegas (monobjetivo o zona).</li>
<li><strong>Elementos,</strong> de uno a cuatro, y ninguno para una mula. No hay ninguno por defecto: el optimizador nunca adivina tu elemento. Busca el turno más potente con los hechizos de daños de tus elementos. Puede dar prioridad a uno solo.</li>
<li><strong>Tus combates.</strong> Monstruos o jugadores, y los PM que gastas andando cada turno.</li>
<li><strong>Presupuesto.</strong> "Accesible" descarta reliquias y épicos salvo que los bloquees, y se queda en runas bajas. "Realista" permite los dos y se para antes de las runas más caras. "Máximo" no pone límite.</li>
<li><strong>Lo demás es opcional.</strong> En "Equipo" eliges las rarezas y bloqueas o prohíbes un objeto. En "Mínimos" pones los valores de los que no quieres bajar. "Más opciones" reúne las runas, las sublimaciones, los pasivos, la mascota, la montura y los puntos de características.</li>
</ol>
<p>Si acabas de empezar, ve a lo sencillo: un rol de daños, la distancia a la que suele jugar tu clase, un solo elemento y el presupuesto más parecido al tuyo. Pulsa "Crear mi build". Podrás cambiarlo todo más tarde.</p>

<h2>Lo que te devuelve</h2>
<p>Un equipo completo, con mascota y montura, las runas para los engarces, las sublimaciones, los puntos de características y los pasivos. Se elige todo a la vez porque todo está relacionado: un punto de golpe crítico no vale lo mismo en dos sets distintos.</p>
<p>Hay reglas que no se salta nunca, por mucho que compensara:</p>
<ul>
<li>un objeto [[rarity:5]] y un objeto [[rarity:7]] como mucho, salvo las pocas piezas que los datos del juego no cuentan en ese límite, y nada en la segunda mano con un arma a dos manos;</li>
<li>se respetan las condiciones, la clase y el nivel de cada objeto;</li>
<li>fuera de combate, los PA se quedan en [[cap:AP]], los PM en [[cap:MP]] y los PW en [[cap:WP]];</li>
<li>el equipo nunca deja tus PM o tus PW por debajo de los de un personaje desnudo, y un build a distancia nunca acaba con alcance negativo;</li>
<li>los objetos de rareza "[[rarity:0]]" quedan fuera, salvo que los permitas.</li>
</ul>

<h2>Cómo se cuenta un golpe</h2>
<p>Cada punto de dominio suma un [[points:mastery_percent_per_point]] a los daños base de un hechizo. Los dominios que se aplican se suman sin más: el elemental, más el de melé si el objetivo está a [[rule:melee_mastery_up_to_cells]] casillas o menos, o el de distancia si está más lejos. Un hechizo con [[example:base]] de daños base y un personaje con [[example:mastery]] de dominio:</p>
[[table:hit]]
<p>Un golpe crítico multiplica los daños base por [[rule:critical_multiplier]]. El dominio crítico solo entra en ese golpe, nunca en los demás. Pegar de lado suma un [[bonus:side_hit_multiplier]] y pegar por la espalda un [[bonus:rear_hit_multiplier]].</p>

<h2>¿Dominio, golpe crítico o dominio crítico?</h2>
<p>La duda vuelve con cada objeto. El mismo hechizo, los mismos [[example:mastery]] de dominio y [[example:critical_mastery]] de dominio crítico. Las tres últimas columnas dicen cuánto gana un golpe medio si añades un poco de cada cosa:</p>
[[table:critical]]
<p>Busca a la izquierda tu probabilidad de crítico y lee la fila. El dominio crítico solo alcanza al normal cuando todos tus golpes son críticos, y no vale casi nada en un build que apenas hace críticos. Piensa en él cuando tu probabilidad de crítico ya sea alta.</p>

<h2>Primero los daños, luego la vida</h2>
<p>En un rol de daños, la vida cuenta un [[percent:defense_weight]] de lo que cuentan los daños. Dicho de otra forma: el optimizador renuncia a un 1% de daños si a cambio gana al menos un [[inverse:defense_weight]] de vida. Y hay un tope: los daños de un turno se quedan a menos de un [[percent:damage_floor:pvm]] del set que más daño hace de los que ha visto la búsqueda.</p>
<p>Aquí "vida" quiere decir vida efectiva: los puntos de vida, pero también las resistencias y la anticipación. La resistencia va por capas. Cada 100 puntos quitan un [[complement:resistance_base]] de lo que queda del golpe, así que los primeros son los que más se notan:</p>
[[table:resistance]]
<p>El juego se para en el [[points:resistance_cap_percent]], que alcanzas con [[resistance_cap]] de resistencia. La anticipación es más simple: un golpe anticipado pierde un [[complement:block_multiplier]] de sus daños.</p>

<h2>Qué busca cada rol</h2>
<p>Un rol es una lista de cosas que cuentan, cada una con su peso. Estos son los pesos de partida. Algunas clases tienen los suyos:</p>
[[table:roles]]
<p>Los daños siguen en todos los roles menos en la mula. Es decisión nuestra: un tanque o un curandero también tiene que poder pegar.</p>

<h2>Lo que da por supuesto</h2>
<p>Una herramienta de builds tiene que decidir cosas que el juego deja abiertas. Estas son nuestras respuestas, y son decisiones, no datos del juego:</p>
<ul>
<li>un hechizo se lanza tantas veces como permite el juego por turno y por objetivo, una sola vez si tiene recarga, y un turno que puedas repetir gasta [[rule:wp_spent_per_turn]] PW;</li>
<li>un hechizo de zona alcanza a [[rule:area_targets]] objetivos en un rol de zona;</li>
<li>contra monstruos, el [[percent:received_rear_share:pvm]] de los golpes que recibes llega por la espalda y el [[percent:received_side_share]] de lado;</li>
<li>tu objetivo no tiene ninguna resistencia ni voluntad en particular: no tenemos las características de los monstruos, así que ningún build está ajustado para un jefe concreto;</li>
<li>cada objeto lleva todos los engarces que puede tener, del color que toca y con las runas más altas que permiten su nivel y tu presupuesto.</li>
</ul>
<p>El último punto es el más importante. El resultado es un set al que aspirar, no los daños que harás la tarde que compres el equipo.</p>

<h2>Cómo sacarle más partido</h2>
<ol>
<li>Mira un primer resultado antes de prohibir nada. Enseña hacia dónde tira tu clase.</li>
<li>Prohíbe los objetos que no vas a conseguir, bloquea las piezas que ya tienes y quieres conservar, y pulsa "Buscar de nuevo". El resto se adapta.</li>
<li>Si tus hechizos piden una cantidad concreta de PA, PM o alcance, escríbela en "Mínimos". Cuando ningún set llega, recibes el más cercano que se encontró.</li>
<li>Compara dos sets según cómo juegas, no por un solo número: puede que un poco más de daños valga menos para ti que un PM.</li>
</ol>
<p>La búsqueda va a contrarreloj. Cuando se acaba el tiempo recibes el mejor set encontrado hasta ese momento, y eso no demuestra que no exista otro mejor. Si un resultado te extraña, lee "Lo que no se cuenta", debajo del build: ahí están los efectos que se quedan fuera de las cifras.</p>

<p><em>Una parte de las fórmulas de daños y de vida no está en los datos del juego que leemos. Las dedujeron otros jugadores, y <a href="[[link:credits]]">la página de créditos de Wakfu</a> cuenta quién encontró qué. Para seguir: <a href="[[link:wakfu-enchantment]]">encantamiento y sublimaciones</a>, o <a href="[[link:wakfu-aptitudes]]">dónde poner tus puntos de características</a>.</em></p>
''',
            },
            'pt': {
                'slug': 'como-funciona-o-otimizador-de-wakfu',
                'title': 'Como funciona o otimizador de Wakfu',
                'desc': 'O que o otimizador de Wakfu pede, como ele conta um golpe, quanto a vida ou a cura pesam em cada função e o que fica de fora. Todos os números são calculados pelo próprio site.',
                'lead': 'Você dá uma classe, um nível, seus elementos e uma função, e o otimizador escolhe o equipamento. Veja o que ele conta, com números de verdade, para saber quando confiar no resultado e quando mudar o que você pediu.',
                'body': '''
<h2>O que você informa</h2>
<p><a href="[[link:setup]]">"Criar um build"</a>, na <a href="[[link:home]]">página de Wakfu</a>, abre tudo o que o otimizador pergunta, de cima para baixo:</p>
<ol>
<li><strong>Seu personagem.</strong> A classe decide de quais feitiços vêm os seus danos. O nível decide quais itens, runas, passivos e pontos de habilidades você pode usar.</li>
<li><strong>Função.</strong> Danos, tanque, curas, apoio, posicionamento, entrave ou mula. Para danos, diga também de onde você bate (curta distância, distância ou ambas) e em quem você bate (alvo único ou área).</li>
<li><strong>Elementos,</strong> de um a quatro, e nenhum para uma mula. Não existe um padrão: o otimizador nunca adivinha o seu elemento. Ele busca o turno mais forte com os feitiços de dano dos elementos que você escolheu. Pode dar preferência a um só.</li>
<li><strong>Seus combates.</strong> Monstros ou jogadores, e os PM que você gasta andando a cada turno.</li>
<li><strong>Orçamento.</strong> "Acessível" exclui relíquias e épicos, a menos que você os trave, e fica nas runas baixas. "Realista" permite os dois e para antes das runas mais caras. "Máximo" não põe limite.</li>
<li><strong>O resto é opcional.</strong> Em "Equipamento" você escolhe as raridades e trava ou proíbe um item. Em "Mínimos" ficam os valores abaixo dos quais você não aceita descer. "Mais opções" reúne as runas, as sublimações, os passivos, o mascote, a montaria e os pontos de habilidades.</li>
</ol>
<p>Se você está começando, vá pelo simples: uma função de danos, a distância em que a sua classe costuma jogar, um só elemento e o orçamento mais próximo do seu. Clique em "Criar meu build". Você poderá mudar tudo depois.</p>

<h2>O que ele devolve</h2>
<p>Um equipamento completo, com mascote e montaria, as runas para os engastes, as sublimações, os pontos de habilidades e os passivos. Tudo é escolhido junto, porque uma coisa depende da outra: um ponto de golpe crítico não vale o mesmo em dois sets diferentes.</p>
<p>Algumas regras nunca são quebradas, mesmo quando compensaria:</p>
<ul>
<li>no máximo um item de raridade [[rarity:5]] e um item [[rarity:7]], fora as poucas peças que os dados do jogo não contam nesse limite, e nada na segunda mão com uma arma de duas mãos;</li>
<li>as condições, a classe e o nível de cada item são respeitados;</li>
<li>fora de combate, os PA param em [[cap:AP]], os PM em [[cap:MP]] e os PW em [[cap:WP]];</li>
<li>o equipamento nunca deixa seus PM ou PW abaixo dos de um personagem sem nada, e um build de distância nunca termina com alcance negativo;</li>
<li>itens da raridade "[[rarity:0]]" ficam de fora, a não ser que você permita.</li>
</ul>

<h2>Como um golpe é contado</h2>
<p>Cada ponto de domínio soma [[points:mastery_percent_per_point]] aos danos base de um feitiço. Os domínios que valem para o golpe simplesmente se somam: o elementar, mais o de curta distância se o alvo está a até [[rule:melee_mastery_up_to_cells]] células, ou o de distância se está mais longe. Um feitiço com [[example:base]] de danos base e um personagem com [[example:mastery]] de domínio:</p>
[[table:hit]]
<p>Um golpe crítico multiplica os danos base por [[rule:critical_multiplier]]. O domínio de crítico só entra nesse golpe, nunca nos outros. Bater de lado soma [[bonus:side_hit_multiplier]], bater pelas costas soma [[bonus:rear_hit_multiplier]].</p>

<h2>Domínio, golpe crítico ou domínio de crítico?</h2>
<p>A dúvida volta a cada item. Mesmo feitiço, mesmos [[example:mastery]] de domínio e [[example:critical_mastery]] de domínio de crítico. As três últimas colunas mostram quanto um golpe médio ganha se você somar um pouco de cada:</p>
[[table:critical]]
<p>Ache sua chance de crítico à esquerda e leia a linha. O domínio de crítico só alcança o domínio comum quando todos os golpes são críticos, e não vale quase nada em um build que raramente dá crítico. Pense nele quando a sua chance de crítico já for alta.</p>

<h2>Primeiro os danos, depois a vida</h2>
<p>Em uma função de danos, a vida conta [[percent:defense_weight]] do que contam os danos. Em outras palavras, o otimizador abre mão de 1% de danos se ganhar pelo menos [[inverse:defense_weight]] de vida em troca. E existe um limite: os danos de um turno ficam no máximo [[percent:damage_floor:pvm]] abaixo do set mais forte que a busca encontrou.</p>
<p>"Vida" aqui é vida efetiva: os pontos de vida, mas também as resistências e a parada. A resistência funciona em camadas. Cada 100 pontos tiram [[complement:resistance_base]] do que sobra do golpe, então os primeiros são os que mais se sentem:</p>
[[table:resistance]]
<p>O jogo para em [[points:resistance_cap_percent]], o que você alcança com [[resistance_cap]] de resistência. A parada é mais simples: um golpe com parada perde [[complement:block_multiplier]] dos danos.</p>

<h2>O que cada função procura</h2>
<p>Uma função é uma lista de coisas que contam, cada uma com o seu peso. Estes são os pesos iniciais. Algumas classes têm os seus:</p>
[[table:roles]]
<p>Os danos continuam em todas as funções, menos na mula. É uma escolha nossa: um tanque ou um curandeiro também precisa conseguir bater.</p>

<h2>O que ele supõe</h2>
<p>Uma ferramenta de builds precisa resolver perguntas que o jogo deixa em aberto. Estas são as nossas respostas, e são escolhas, não fatos do jogo:</p>
<ul>
<li>um feitiço é lançado quantas vezes o jogo permitir por turno e por alvo, uma só vez se tiver recarga, e um turno que dá para repetir gasta [[rule:wp_spent_per_turn]] PW;</li>
<li>um feitiço de área acerta [[rule:area_targets]] alvos em uma função de área;</li>
<li>contra monstros, [[percent:received_rear_share:pvm]] dos golpes que você recebe vêm pelas costas e [[percent:received_side_share]] de lado;</li>
<li>o cálculo não usa resistências específicas do alvo e considera que ele tem zero pontos de vontade: não temos as características dos monstros, então nenhum build é ajustado para um chefe específico;</li>
<li>cada item tem todos os engastes que pode ter, na cor certa e com as runas mais altas que o nível dele e o seu orçamento permitem.</li>
</ul>
<p>O último ponto é o mais importante. O resultado é um set para mirar, não os danos que você vai causar na noite em que comprar o equipamento.</p>

<h2>Como conseguir uma resposta melhor</h2>
<ol>
<li>Olhe um primeiro resultado antes de proibir qualquer coisa. Ele mostra para que lado a sua classe puxa.</li>
<li>Proíba os itens que você nunca vai conseguir, trave as peças que já tem e quer manter, e clique em "Buscar de novo". O resto se adapta.</li>
<li>Se os seus feitiços pedem uma quantidade certa de PA, PM ou alcance, escreva em "Mínimos". Quando nenhum set chega lá, você recebe o mais próximo encontrado.</li>
<li>Compare dois sets pelo que você joga, não por um número só: talvez um pouco mais de danos valha menos para você do que um PM.</li>
</ol>
<p>A busca corre contra o relógio. Quando o tempo acaba, você recebe o melhor set encontrado até ali, e isso não prova que não exista outro melhor. Se um resultado parecer estranho, leia "O que não é contado", abaixo do build: ali estão os efeitos que ficaram fora dos números.</p>

<p><em>Uma parte das fórmulas de danos e de vida não está nos dados do jogo que lemos. Foram jogadores que as descobriram, e <a href="[[link:credits]]">a página de créditos de Wakfu</a> diz quem achou o quê. A seguir: <a href="[[link:wakfu-enchantment]]">encantamento e sublimações</a>, ou <a href="[[link:wakfu-aptitudes]]">onde colocar seus pontos de habilidades</a>.</em></p>
''',
            },
            'de': {
                'slug': 'so-funktioniert-der-wakfu-optimierer',
                'title': 'So funktioniert der Wakfu-Optimierer',
                'desc': 'Was der Wakfu-Optimierer von dir braucht, wie er einen Treffer rechnet, was in jeder Rolle zählt und was er weglässt. Alle Zahlen rechnet die Seite selbst aus.',
                'lead': 'Du gibst Klasse, Stufe, Elemente und Rolle an, und der Optimierer sucht die Ausrüstung aus. Hier steht, was er dabei zählt, mit echten Zahlen. So weißt du, wann du einem Ergebnis trauen kannst und wann du besser deine Angaben änderst.',
                'body': '''
<h2>Was du ihm sagst</h2>
<p><a href="[[link:setup]]">"Build erstellen"</a> auf <a href="[[link:home]]">der Wakfu-Seite</a> öffnet alles, was der Optimierer wissen will, von oben nach unten:</p>
<ol>
<li><strong>Dein Charakter.</strong> Die Klasse bestimmt, aus welchen Zaubern dein Schaden kommt. Die Stufe bestimmt, welche Gegenstände, Runen, passiven Zauber und Eigenschaftspunkte du nutzen kannst.</li>
<li><strong>Rolle.</strong> Schaden, Tank, Heilung, Unterstützung, Positionierung, Behinderung oder Mule. Beim Schaden sagst du auch, von wo du zuschlägst (Nahkampf, Fernkampf oder beides) und was du triffst (Einzelziel oder Fläche).</li>
<li><strong>Elemente,</strong> eins bis vier, bei der Mule keins. Eine Voreinstellung gibt es nicht: Der Optimierer rät dein Element nie. Er sucht mit den Schadenszaubern deiner Elemente die stärkste Runde. Dabei kann er ein einziges Element bevorzugen.</li>
<li><strong>Deine Kämpfe.</strong> Monster oder Spieler, und die MP, die du pro Runde fürs Laufen ausgibst.</li>
<li><strong>Budget.</strong> "Erschwinglich" lässt Relikte und epische Teile weg, außer du legst sie fest. Die Runen bleiben niedrig. "Realistisch" erlaubt beides und hört vor den teuersten Runen auf. "Maximum" setzt keine Grenze.</li>
<li><strong>Der Rest ist freiwillig.</strong> Unter "Ausrüstung" wählst du die Seltenheiten und kannst einen Gegenstand festlegen oder verbieten. Unter "Mindestwerte" stehen die Werte, die du nicht unterschreiten willst. "Weitere Optionen" sammelt Runen, Sublimationen, passive Zauber, Vertrauten, Reittier und Eigenschaftspunkte.</li>
</ol>
<p>Wenn du neu anfängst, halte es einfach: eine Schadensrolle, die Entfernung, auf der deine Klasse meistens spielt, ein Element und das Budget, das am besten zu dir passt. Klick auf "Meinen Build erstellen". Du kannst später alles ändern.</p>
<p>Wakfu hat keine deutsche Übersetzung. Namen und Werte aus dem Spiel stehen deshalb hier so, wie du sie im englischen Client findest.</p>

<h2>Was du zurückbekommst</h2>
<p>Eine komplette Ausrüstung samt Vertrautem und Reittier, die Runen für die Sockel, die Sublimationen, die Eigenschaftspunkte und die passiven Zauber. Alles wird gemeinsam gewählt, weil alles zusammenhängt: Ein Punkt Critical Hit ist auf zwei verschiedenen Sets nicht gleich viel wert.</p>
<p>Einige Regeln werden nie gebrochen, auch wenn es sich lohnen würde:</p>
<ul>
<li>höchstens ein Gegenstand der Seltenheit [[rarity:5]] und einer der Seltenheit [[rarity:7]], bis auf die wenigen Teile, die in den Spieldaten nicht zu dieser Grenze zählen, und nichts in der zweiten Hand bei einer zweihändigen Waffe;</li>
<li>Bedingungen, Klasse und Stufe jedes Gegenstands werden eingehalten;</li>
<li>außerhalb des Kampfes ist bei [[cap:AP]] AP, [[cap:MP]] MP und [[cap:WP]] WP Schluss;</li>
<li>die Ausrüstung drückt deine MP und WP nie unter die eines nackten Charakters, und ein Fernkampf-Build endet nie mit negativer Reichweite;</li>
<li>Gegenstände der Seltenheit "[[rarity:0]]" bleiben außen vor, solange du sie nicht erlaubst.</li>
</ul>

<h2>Wie ein Treffer gerechnet wird</h2>
<p>Jeder Punkt Mastery legt [[points:mastery_percent_per_point]] auf den Grundschaden eines Zaubers drauf. Was für den Treffer gilt, wird einfach addiert: Elemental Mastery, dazu Melee Mastery, wenn dein Ziel höchstens [[rule:melee_mastery_up_to_cells]] Felder entfernt ist, oder Distance Mastery, wenn es weiter weg steht. Ein Zauber mit [[example:base]] Grundschaden und ein Charakter mit [[example:mastery]] Mastery:</p>
[[table:hit]]
<p>Ein kritischer Treffer multipliziert den Grundschaden mit [[rule:critical_multiplier]]. Critical Mastery zählt nur bei diesem Treffer und bei keinem anderen. Ein Treffer von der Seite bringt [[bonus:side_hit_multiplier]] mehr, einer in den Rücken [[bonus:rear_hit_multiplier]].</p>

<h2>Mastery, Critical Hit oder Critical Mastery?</h2>
<p>Die Frage stellt sich bei jedem Gegenstand neu. Derselbe Zauber, dieselben [[example:mastery]] Mastery und dazu [[example:critical_mastery]] Critical Mastery. Die letzten drei Spalten zeigen, was ein durchschnittlicher Treffer gewinnt, wenn du von jedem etwas drauflegst:</p>
[[table:critical]]
<p>Such links deine kritische Trefferchance und lies die Zeile. Critical Mastery holt die normale Mastery erst ein, wenn jeder Treffer kritisch ist, und auf einem Build, der selten kritisch trifft, bringt sie fast nichts. Interessant wird sie, wenn deine kritische Trefferchance schon hoch ist.</p>

<h2>Erst der Schaden, dann das Leben</h2>
<p>In einer Schadensrolle zählt Leben [[percent:defense_weight]] von dem, was Schaden zählt. Anders gesagt: Der Optimierer gibt 1 % Schaden her, wenn er dafür mindestens [[inverse:defense_weight]] Leben bekommt. Dazu kommt eine Grenze: Der Schaden einer Runde bleibt höchstens [[percent:damage_floor:pvm]] unter dem stärksten Set, das die Suche gesehen hat.</p>
<p>Mit "Leben" ist das effektive Leben gemeint: Health Points, aber auch Resistance und Block. Resistance wirkt in Schichten. Je 100 Punkte nehmen [[complement:resistance_base]] von dem weg, was vom Treffer noch übrig ist. Die ersten spürst du deshalb am meisten:</p>
[[table:resistance]]
<p>Bei [[points:resistance_cap_percent]] macht das Spiel Schluss, und die erreichst du mit [[resistance_cap]] Resistance. Block ist einfacher: Ein geblockter Treffer verliert [[complement:block_multiplier]] seines Schadens.</p>

<h2>Was jede Rolle sucht</h2>
<p>Eine Rolle ist eine Liste von Dingen, die zählen, jedes mit seinem Gewicht. Das hier sind die Startwerte. Einige Klassen haben eigene:</p>
[[table:roles]]
<p>Schaden zählt in jeder Rolle außer der Mule. Das ist unsere Entscheidung: Auch ein Tank oder ein Heiler soll noch zuschlagen können.</p>

<h2>Wovon er ausgeht</h2>
<p>Ein Build-Werkzeug muss Fragen entscheiden, die das Spiel offen lässt. Das sind unsere Antworten, also Entscheidungen und keine Fakten aus dem Spiel:</p>
<ul>
<li>ein Zauber wird pro Runde und pro Ziel so oft gewirkt, wie das Spiel es erlaubt, mit Abklingzeit nur einmal, und eine Runde, die du wiederholen kannst, kostet [[rule:wp_spent_per_turn]] WP;</li>
<li>ein Flächenzauber trifft in einer Flächenrolle [[rule:area_targets]] Ziele;</li>
<li>gegen Monster kommen [[percent:received_rear_share:pvm]] der Treffer, die du einsteckst, von hinten und [[percent:received_side_share]] von der Seite;</li>
<li>dein Ziel hat weder besondere Resistance noch Force of Will: Uns fehlen die Werte der Monster, kein Build ist also auf einen bestimmten Boss zugeschnitten;</li>
<li>jeder Gegenstand hat alle Sockel, die er haben kann, in der passenden Farbe und mit den höchsten Runen, die seine Stufe und dein Budget zulassen.</li>
</ul>
<p>Der letzte Punkt ist der wichtigste. Das Ergebnis ist ein Set, auf das du hinarbeitest, und nicht der Schaden, den du am Abend des Einkaufs machst.</p>

<h2>So bekommst du eine bessere Antwort</h2>
<ol>
<li>Schau dir ein erstes Ergebnis an, bevor du etwas verbietest. Es zeigt, wohin deine Klasse will.</li>
<li>Verbiete die Gegenstände, an die du nie kommst, leg die Teile fest, die du schon hast und behalten willst, und klick auf "Erneut suchen". Der Rest passt sich an.</li>
<li>Brauchen deine Zauber eine bestimmte Menge AP, MP oder Reichweite, trag sie unter "Mindestwerte" ein. Schafft das kein Set, bekommst du das nächstbeste, das gefunden wurde.</li>
<li>Vergleiche zwei Sets danach, wie du spielst, und nicht nach einer einzigen Zahl: Ein paar Prozent Schaden sind dir vielleicht weniger wert als ein MP.</li>
</ol>
<p>Die Suche läuft gegen die Uhr. Ist die Zeit um, bekommst du das beste Set, das bis dahin gefunden wurde. Dass es kein besseres gibt, ist damit nicht bewiesen. Wundert dich ein Ergebnis, lies unter dem Build "Was nicht gezählt wird": Dort stehen die Effekte, die in den Zahlen fehlen.</p>

<p><em>Ein Teil der Formeln für Schaden und Leben steht nicht in den Spieldaten, die wir lesen. Spieler haben sie herausgefunden, und <a href="[[link:credits]]">die Seite mit den Wakfu-Quellen</a> nennt, von wem was stammt. Weiter geht es mit <a href="[[link:wakfu-enchantment]]">Verzauberung und Sublimationen</a> oder damit, <a href="[[link:wakfu-aptitudes]]">wohin deine Eigenschaftspunkte gehören</a>.</em></p>
''',
            },
        },
    },
    'wakfu-enchantment': {
        'published': '2026-12-21',
        'i18n': {
            'en': {
                'slug': 'wakfu-enchantment-sublimations',
                'title': 'Wakfu enchantment and sublimations explained',
                'desc': 'Sockets, colors, shards and sublimations in Wakfu: which rune goes where, what each level costs, how a sublimation reads your sockets. Tables taken from the game data.',
                'lead': 'Enchantment is what you add to your gear yourself. Which rune goes in which socket, what it costs, and how to fit a sublimation without wasting shards.',
                'body': '''
<h2>The idea in one minute</h2>
<p>Most gear has sockets, up to [[sockets]] on one item. A socket holds an effect, which this site calls a rune, and shards raise its level. The color of the socket decides which runes it takes: red, green or blue. A white socket, the round one, takes them all.</p>
<p>On top of that, three sockets in the right order can hold a sublimation, an extra bonus for the whole character. In game, you do all of this at an enchantment workshop.</p>

<h2>Which rune goes where</h2>
<p>Every rune has a color, and every rune counts double on one or two kinds of item. That doubling is the first thing to learn, because it is free:</p>
[[table:runes]]
<p>Two of these runes have no matching stat in the data we read, so the site cannot count them. It says so rather than guess a value.</p>

<h2>What a level costs</h2>
<p>A rune goes up to level [[tiers]], but the item sets the limit: a low level item cannot hold a high level rune. The price climbs fast:</p>
[[table:tiers]]
<p>The last level alone is [[last_step]] of the whole bill. On an item you will replace in a few levels, stopping one or two levels early costs you little and saves most of the bill.</p>

<h2>A worked example</h2>
<p>You are level [[example:item_level]], you play at a distance and you have two items of your level: a belt and a cloak. Both take runes up to level [[tier:200]], which is [[shards_for:200]] shards per socket.</p>
<ul>
<li>[[rune_name:27098]] in a red socket gives [[rune:27098:200:BELT]] on the belt, because it is doubled there, and only [[rune:27098:200:BACK]] on the cloak.</li>
<li>On the cloak, [[rune_name:27094]] in a blue socket gives [[rune:27094:200:BACK]]. It beats the red one.</li>
</ul>
<p>Same shards, a third more on the cloak and twice as much on the belt, only by choosing the right place. So start from the doubled runes, then look at the colors you have.</p>

<h2>Changing sockets</h2>
<p>Here is what the game's own help says about it:</p>
<ul>
<li>Sacrificing an identical item gives [[charges]] charges. One charge changes the number of sockets, their colors, or their order. You can also trade that item for one extra socket, guaranteed, of any color.</li>
<li>The number of sockets never goes down.</li>
<li>Once a socket has been enchanted with shards, the colors can no longer be rerolled. The order still can.</li>
<li>An empty socket can be recolored on its own, but it never turns white that way. White is the rarest color when you reroll them all.</li>
<li>Lowering a rune gives back [[refund]] of its shards, and swapping it for another costs nothing.</li>
</ul>
<p>So the order of work is always the same: number of sockets first, colors next, then their order. Shards and the sublimation come last, once all that is settled.</p>

[[if:sublimations]]<h2>How a sublimation reads your sockets</h2>
<p>A sublimation asks for three colors in a precise order, side by side. An item with four sockets gives it two chances to fit. White stands for any color. [[state:6026]], for example, wants [[pattern:6026]]:</p>
[[table:pattern:6026]]
<p>An item takes one sublimation of this kind. Once it is there, you can no longer reroll the colors or the order. Removing or replacing a sublimation destroys it, so check the order twice.</p>

<h2>Levels add up, up to a limit</h2>
<p>The same sublimation on several items adds its levels together, until it reaches its highest level. With [[state:6026]] again:</p>
[[table:stack:6026]]
<p>Past the limit, one more copy gives nothing at all. That item is better off with something else.</p>

<h2>The ones that always work</h2>
<p>Many sublimations depend on the fight: your health, your position, the turn. These give plain stats with no condition, which makes them the easiest to plan around. Mind the ones that take something in exchange:</p>
[[table:sublimations]]
<p>The table shows what the site can read as a stat. If the description in game says more, trust the game.</p>

<h2>Relic and epic sublimations</h2>
<p>These do not ask for colors, and they come on top of a three-color one. A [[rarity:5]] item can take one relic sublimation and an [[rarity:7]] item one epic sublimation. You get one of each at most, so choose these two sublimations for the whole build.</p>

<h2>What the site counts</h2>
<p>The data holds [[sublimations:normal]] three-color sublimations, [[sublimations:relic]] relic ones and [[sublimations:epic]] epic ones. The optimizer puts a number on those that change your stats, with or without a condition on the build: [[sublimations:normal:counted]], [[sublimations:relic:counted]] and [[sublimations:epic:counted]] of them. The others depend on the fight or change something that is not a stat, so it has no honest number for them. It leaves them out, which does not make them bad.</p>
<p>It also assumes you can get any sublimation it picks, at any level that exists. We do not know what they cost on your server, so treat an expensive one as a goal. To try others, open the build in the "Enchantment workshop": it shows how your totals change.</p>[[/if]]

<p><em>Curious about how all this is weighed? Read <a href="[[link:wakfu-optimizer]]">how the optimizer works</a>. Then place <a href="[[link:wakfu-aptitudes]]">your characteristic points</a>.</em></p>
''',
            },
            'fr': {
                'slug': 'enchantement-sublimations-wakfu',
                'title': 'Enchantement et sublimations dans Wakfu',
                'desc': 'Châsses, couleurs, éclats et sublimations dans Wakfu : quelle rune va où, ce que coûte chaque niveau, comment une sublimation lit tes châsses. Tableaux tirés des données du jeu.',
                'lead': "L'enchantement, c'est ce que tu ajoutes toi-même à ton équipement. Quelle rune mettre dans quelle châsse, ce que ça coûte, et comment poser une sublimation sans gâcher tes éclats.",
                'body': '''
<h2>L'idée en une minute</h2>
<p>La plupart des équipements ont des châsses, jusqu'à [[sockets]] sur un objet. Une châsse accueille un effet, que le site appelle une rune, et les éclats font monter son niveau. La couleur de la châsse décide des runes qu'elle accepte : rouge, verte ou bleue. La châsse blanche, celle qui est ronde, les accepte toutes.</p>
<p>Et par-dessus, trois châsses dans le bon ordre peuvent accueillir une sublimation, un bonus en plus pour tout le personnage. En jeu, tout ça se fait à un atelier d'enchantement.</p>

<h2>Quelle rune va où</h2>
<p>Chaque rune a sa couleur, et chaque rune compte double sur un ou deux types d'objets. Ce doublement est la première chose à retenir, parce qu'il ne coûte rien :</p>
[[table:runes]]
<p>Deux de ces runes ne correspondent à aucune caractéristique dans les données qu'on lit, donc le site ne peut pas les compter. Il préfère le dire plutôt que d'inventer une valeur.</p>

<h2>Ce que coûte un niveau</h2>
<p>Une rune monte jusqu'au niveau [[tiers]], mais c'est l'objet qui fixe la limite : un objet de bas niveau ne peut pas porter une rune de haut niveau. Et la note grimpe vite :</p>
[[table:tiers]]
<p>Le dernier niveau représente à lui seul [[last_step]] de la facture. Sur un objet que tu vas remplacer dans quelques niveaux, t'arrêter un ou deux niveaux plus tôt te coûte peu et t'épargne le plus gros de la note.</p>

<h2>Un exemple chiffré</h2>
<p>Tu es niveau [[example:item_level]], tu joues à distance et tu as deux objets de ton niveau : une ceinture et une cape. Les deux acceptent des runes jusqu'au niveau [[tier:200]], soit [[shards_for:200]] éclats par châsse.</p>
<ul>
<li>[[rune_name:27098]] dans une châsse rouge donne [[rune:27098:200:BELT]] sur la ceinture, parce qu'elle y est doublée, et seulement [[rune:27098:200:BACK]] sur la cape.</li>
<li>Sur la cape, [[rune_name:27094]] dans une châsse bleue donne [[rune:27094:200:BACK]]. Elle passe devant la rouge.</li>
</ul>
<p>Les mêmes éclats, un tiers de plus sur la cape et le double sur la ceinture, juste en choisissant le bon endroit. Pars donc des runes doublées, et regarde ensuite les couleurs que tu as.</p>

<h2>Modifier les châsses</h2>
<p>Voilà ce que dit l'aide du jeu elle-même :</p>
<ul>
<li>Sacrifier un objet identique donne [[charges]] charges. Une charge change le nombre de châsses, leurs couleurs ou leur ordre. Tu peux aussi échanger cet objet contre une châsse de plus, garantie, de n'importe quelle couleur.</li>
<li>Le nombre de châsses ne baisse jamais.</li>
<li>Dès qu'une châsse a été enchantée avec des éclats, tu ne peux plus relancer les couleurs. L'ordre, si.</li>
<li>Tu peux relancer la couleur d'une seule châsse vide, mais elle ne devient jamais blanche comme ça. Et quand tu relances toutes les couleurs, le blanc est la couleur la plus rare.</li>
<li>Baisser le niveau d'une rune rend [[refund]] de ses éclats, et la remplacer par une autre ne coûte rien.</li>
</ul>
<p>L'ordre du travail est donc toujours le même : d'abord le nombre de châsses, puis les couleurs, puis leur ordre. Les éclats et la sublimation viennent à la fin, quand tout ça est réglé.</p>

[[if:sublimations]]<h2>Comment une sublimation lit tes châsses</h2>
<p>Une sublimation demande trois couleurs dans un ordre précis, côte à côte. Un objet à quatre châsses lui laisse deux chances de se poser. Le blanc remplace n'importe quelle couleur. [[state:6026]], par exemple, veut [[pattern:6026]] :</p>
[[table:pattern:6026]]
<p>Un objet porte une seule sublimation de ce type. Une fois posée, tu ne peux plus relancer ni les couleurs ni l'ordre. Retirer ou remplacer une sublimation la détruit, alors vérifie l'ordre deux fois.</p>

<h2>Les niveaux s'additionnent, jusqu'à une limite</h2>
<p>La même sublimation sur plusieurs objets additionne ses niveaux, jusqu'à son niveau maximum. Toujours avec [[state:6026]] :</p>
[[table:stack:6026]]
<p>Au-delà de la limite, un exemplaire de plus ne donne rien du tout. Cet objet mérite autre chose.</p>

<h2>Celles qui marchent tout le temps</h2>
<p>Beaucoup de sublimations dépendent du combat : ta vie, ta position, le tour. Celles-ci donnent des caractéristiques sans aucune condition, ce sont les plus simples à prévoir. Méfie-toi quand même de celles qui prennent quelque chose en échange :</p>
[[table:sublimations]]
<p>Le tableau montre ce que le site sait lire comme caractéristique. Si la description en jeu en dit plus, c'est elle qui a raison.</p>

<h2>Sublimations reliques et épiques</h2>
<p>Celles-là ne demandent pas de couleurs, et elles s'ajoutent à une sublimation à trois couleurs. Un objet [[rarity:5]] peut porter une sublimation relique, et un objet [[rarity:7]] une sublimation épique. Tu as droit à une seule sublimation de chaque, alors choisis ces deux-là pour tout le build.</p>

<h2>Ce que le site compte</h2>
<p>Les données contiennent [[sublimations:normal]] sublimations à trois couleurs, [[sublimations:relic]] reliques et [[sublimations:epic]] épiques. L'optimiseur chiffre celles qui changent tes caractéristiques, avec ou sans condition sur le build : [[sublimations:normal:counted]], [[sublimations:relic:counted]] et [[sublimations:epic:counted]] d'entre elles. Les autres dépendent du combat ou changent autre chose qu'une caractéristique : il n'a pas de chiffre honnête à leur donner. Il les laisse de côté, ce qui ne veut pas dire qu'elles sont mauvaises.</p>
<p>Il suppose aussi que tu peux obtenir n'importe laquelle, à n'importe quel niveau existant. On ne connaît pas leur prix sur ton serveur : prends une sublimation chère comme un objectif. Pour en essayer d'autres, ouvre le build dans l'"Atelier d'enchantement" : il montre comment tes totaux changent.</p>[[/if]]

<p><em>Tu veux savoir comment tout ça est pesé ? Lis <a href="[[link:wakfu-optimizer]]">comment fonctionne l'optimiseur</a>. Ensuite, il te reste <a href="[[link:wakfu-aptitudes]]">tes points d'aptitudes</a> à placer.</em></p>
''',
            },
            'es': {
                'slug': 'encantamiento-y-sublimaciones-de-wakfu',
                'title': 'Encantamiento y sublimaciones en Wakfu',
                'desc': 'Engarces, colores, esquirlas y sublimaciones en Wakfu: qué runa va en cada sitio, cuánto cuesta cada nivel y cómo lee tus engarces una sublimación. Tablas sacadas de los datos del juego.',
                'lead': 'El encantamiento es lo que le añades tú a tu equipo. Qué runa poner en cada engarce, cuánto cuesta y cómo colocar una sublimación sin tirar esquirlas.',
                'body': '''
<h2>La idea en un minuto</h2>
<p>Casi todo el equipo tiene engarces, hasta [[sockets]] en un mismo objeto. En cada engarce cabe un efecto, que este sitio llama runa, y las esquirlas le suben el nivel. El color del engarce decide qué runas admite: rojo, verde o azul. El engarce blanco, el redondo, las admite todas.</p>
<p>Además, tres engarces en el orden correcto pueden llevar una sublimación, un bonus extra para todo el personaje. En el juego, todo esto se hace en un taller de encantamiento.</p>

<h2>Qué runa va en cada sitio</h2>
<p>Cada runa tiene su color, y cada runa vale el doble en uno o dos tipos de objeto. Es lo primero que conviene aprenderse, porque sale gratis:</p>
[[table:runes]]
<p>Dos de estas runas no corresponden a ninguna característica en los datos que leemos, así que el sitio no puede contarlas. Preferimos decirlo antes que inventar un valor.</p>

<h2>Cuánto cuesta un nivel</h2>
<p>Una runa llega hasta el nivel [[tiers]], pero el límite lo pone el objeto: uno de nivel bajo no admite una runa de nivel alto. Y el precio se dispara:</p>
[[table:tiers]]
<p>El último nivel se lleva él solo un [[last_step]] de la cuenta. En un objeto que vas a cambiar dentro de unos niveles, quedarte uno o dos niveles por debajo apenas se nota y te ahorra la mayor parte.</p>

<h2>Un ejemplo con números</h2>
<p>Eres de nivel [[example:item_level]], juegas a distancia y tienes dos objetos de tu nivel: un cinturón y una capa. Los dos admiten runas hasta el nivel [[tier:200]], que son [[shards_for:200]] esquirlas por engarce.</p>
<ul>
<li>[[rune_name:27098]] en un engarce rojo da [[rune:27098:200:BELT]] en el cinturón, porque ahí se duplica, y solo [[rune:27098:200:BACK]] en la capa.</li>
<li>En la capa, [[rune_name:27094]] en un engarce azul da [[rune:27094:200:BACK]]. Le gana a la roja.</li>
</ul>
<p>Las mismas esquirlas, un tercio más en la capa y el doble en el cinturón, solo por elegir bien el sitio. Empieza por las runas que se duplican y mira después los colores que tienes.</p>

<h2>Cambiar los engarces</h2>
<p>Esto es lo que dice la propia ayuda del juego:</p>
<ul>
<li>Sacrificar un objeto idéntico da [[charges]] cargas. Con una carga cambias el número de engarces, sus colores o su orden. También puedes cambiar ese objeto por un engarce extra, garantizado, de cualquier color.</li>
<li>El número de engarces nunca baja.</li>
<li>En cuanto un engarce está encantado con esquirlas, ya no puedes volver a tirar los colores. El orden sí.</li>
<li>Un engarce vacío puede cambiar de color él solo, pero así nunca sale blanco. Y cuando los cambias todos, el blanco es el más raro.</li>
<li>Bajar el nivel de una runa devuelve el [[refund]] de sus esquirlas, y sustituirla por otra no cuesta nada.</li>
</ul>
<p>Por eso el orden de trabajo es siempre el mismo: primero el número de engarces, luego los colores, luego su orden. Las esquirlas y la sublimación van al final, cuando todo lo demás está decidido.</p>

[[if:sublimations]]<h2>Cómo lee tus engarces una sublimación</h2>
<p>Una sublimación pide tres colores en un orden exacto y seguidos. Un objeto con cuatro engarces le da dos oportunidades de encajar. El blanco vale por cualquier color. [[state:6026]], por ejemplo, quiere [[pattern:6026]]:</p>
[[table:pattern:6026]]
<p>Cada objeto lleva una sola sublimación de este tipo. Una vez puesta, ya no puedes volver a tirar ni los colores ni el orden. Si la quitas o la sustituyes, se pierde para siempre, así que mira el orden dos veces.</p>

<h2>Los niveles se suman, hasta un límite</h2>
<p>La misma sublimación en varios objetos suma sus niveles, hasta llegar a su nivel máximo. Seguimos con [[state:6026]]:</p>
[[table:stack:6026]]
<p>Pasado el límite, una copia más no da nada de nada. Ese objeto se merece otra cosa.</p>

<h2>Las que funcionan siempre</h2>
<p>Muchas sublimaciones dependen del combate: tu vida, tu posición, el turno. Estas dan características sin ninguna condición, y por eso son las más fáciles de planificar. Ojo con las que te quitan algo a cambio:</p>
[[table:sublimations]]
<p>La tabla muestra lo que el sitio sabe leer como característica. Si la descripción del juego dice algo más, manda el juego.</p>

<h2>Sublimaciones reliquia y épicas</h2>
<p>Estas no piden colores y se suman a la de tres colores. Un objeto [[rarity:5]] admite una sublimación reliquia, y un objeto [[rarity:7]] una sublimación épica. Puedes llevar una sublimación de cada tipo como mucho, así que elige esas dos pensando en todo el build.</p>

<h2>Lo que cuenta el sitio</h2>
<p>En los datos hay [[sublimations:normal]] sublimaciones de tres colores, [[sublimations:relic]] reliquia y [[sublimations:epic]] épicas. El optimizador pone número a las que cambian tus características, con o sin condición sobre el build: [[sublimations:normal:counted]], [[sublimations:relic:counted]] y [[sublimations:epic:counted]] respectivamente. Las demás dependen del combate o cambian algo que no es una característica, y no tiene un número honesto que darles. Las deja fuera, y eso no quiere decir que sean malas.</p>
<p>También da por hecho que puedes conseguir cualquiera, en cualquier nivel que exista. No sabemos lo que cuestan en tu servidor, así que tómate una sublimación cara como un objetivo. Para probar otras, abre el build en el "Taller de encantamiento": enseña cómo cambian tus totales.</p>[[/if]]

<p><em>¿Quieres saber cómo se pesa todo esto? Lee <a href="[[link:wakfu-optimizer]]">cómo funciona el optimizador</a>. Después te quedan por repartir <a href="[[link:wakfu-aptitudes]]">tus puntos de características</a>.</em></p>
''',
            },
            'pt': {
                'slug': 'encantamento-e-sublimacoes-de-wakfu',
                'title': 'Encantamento e sublimações no Wakfu',
                'desc': 'Engastes, cores, fragmentos e sublimações no Wakfu: qual runa vai onde, quanto custa cada nível e como uma sublimação lê os seus engastes. Tabelas tiradas dos dados do jogo.',
                'lead': 'O encantamento é o que você mesmo acrescenta ao seu equipamento. Veja qual runa colocar em cada engaste, quanto custa e como encaixar uma sublimação sem desperdiçar fragmentos.',
                'body': '''
<h2>A ideia em um minuto</h2>
<p>Quase todo equipamento tem engastes, até [[sockets]] em um mesmo item. Em cada engaste cabe um efeito, que este site chama de runa, e os fragmentos aumentam o nível dele. A cor do engaste decide quais runas ele aceita: vermelho, verde ou azul. O engaste branco, que é o redondo, aceita todas.</p>
<p>Além disso, três engastes na ordem certa podem receber uma sublimação, um bônus extra para o personagem inteiro. No jogo, tudo isso é feito em um ateliê de encantamento.</p>

<h2>Qual runa vai onde</h2>
<p>Cada runa tem a sua cor, e cada runa vale o dobro em um ou dois tipos de item. É a primeira coisa a decorar, porque sai de graça:</p>
[[table:runes]]
<p>Duas dessas runas não correspondem a nenhuma característica nos dados que lemos, então o site não consegue contá-las. Preferimos dizer isso a inventar um valor.</p>

<h2>Quanto custa um nível</h2>
<p>Uma runa vai até o nível [[tiers]], mas quem define o limite é o item: um item de nível baixo não aceita uma runa de nível alto. E o preço sobe rápido:</p>
[[table:tiers]]
<p>Só o último nível representa [[last_step]] da conta. Em um item que você vai trocar daqui a alguns níveis, parar um ou dois níveis antes quase não faz falta e economiza a maior parte.</p>

<h2>Um exemplo com números</h2>
<p>Você está no nível [[example:item_level]], joga à distância e tem dois itens do seu nível: um cinto e uma capa. Os dois aceitam runas até o nível [[tier:200]], ou seja, [[shards_for:200]] fragmentos por engaste.</p>
<ul>
<li>[[rune_name:27098]] em um engaste vermelho dá [[rune:27098:200:BELT]] no cinto, porque ali a runa dobra, e só [[rune:27098:200:BACK]] na capa.</li>
<li>Na capa, [[rune_name:27094]] em um engaste azul dá [[rune:27094:200:BACK]]. Ganha da vermelha.</li>
</ul>
<p>Os mesmos fragmentos, um terço a mais na capa e o dobro no cinto, só por escolher o lugar certo. Comece pelas runas que dobram e depois veja as cores que você tem.</p>

<h2>Mudar os engastes</h2>
<p>É isto que a própria ajuda do jogo diz:</p>
<ul>
<li>Sacrificar um item idêntico dá [[charges]] cargas. Uma carga muda a quantidade de engastes, as cores ou a ordem. Você também pode trocar esse item por um engaste extra, garantido, de qualquer cor.</li>
<li>A quantidade de engastes nunca diminui.</li>
<li>Depois que um engaste foi encantado com fragmentos, não dá mais para sortear as cores. Ainda dá para mudar a ordem.</li>
<li>Um engaste vazio pode mudar de cor sozinho, mas assim ele nunca fica branco. E, quando você sorteia todas as cores, o branco é a cor mais rara.</li>
<li>Baixar o nível de uma runa devolve [[refund]] dos fragmentos, e trocá-la por outra não custa nada.</li>
</ul>
<p>Por isso a ordem do trabalho é sempre a mesma: primeiro a quantidade de engastes, depois as cores, depois a ordem delas. Os fragmentos e a sublimação ficam para o fim, quando o resto estiver decidido.</p>

[[if:sublimations]]<h2>Como uma sublimação lê os seus engastes</h2>
<p>Uma sublimação pede três cores em uma ordem exata, lado a lado. Um item com quatro engastes dá a ela duas chances de encaixar. O branco vale por qualquer cor. [[state:6026]], por exemplo, quer [[pattern:6026]]:</p>
[[table:pattern:6026]]
<p>Cada item leva uma única sublimação desse tipo. Depois de colocada, não dá mais para sortear as cores nem a ordem. Se você tirar ou trocar a sublimação, ela se perde de vez, então confira a ordem duas vezes.</p>

<h2>Os níveis se somam, até um limite</h2>
<p>A mesma sublimação em vários itens soma os níveis, até chegar ao nível máximo dela. Ainda com [[state:6026]]:</p>
[[table:stack:6026]]
<p>Passando do limite, mais uma cópia não dá absolutamente nada. Esse item merece outra coisa.</p>

<h2>As que funcionam sempre</h2>
<p>Muitas sublimações dependem do combate: a sua vida, a sua posição, o turno. Estas dão características sem nenhuma condição, e por isso são as mais fáceis de planejar. Cuidado com as que cobram algo em troca:</p>
[[table:sublimations]]
<p>A tabela mostra o que o site consegue ler como característica. Se a descrição no jogo disser algo a mais, vale o que diz o jogo.</p>

<h2>Sublimações relíquia e épicas</h2>
<p>Essas não pedem cores e se somam à de três cores. Um item de raridade [[rarity:5]] aceita uma sublimação relíquia, e um item [[rarity:7]] aceita uma sublimação épica. Você usa no máximo uma sublimação de cada, então escolha essas duas pensando no build inteiro.</p>

<h2>O que o site conta</h2>
<p>Os dados têm [[sublimations:normal]] sublimações de três cores, [[sublimations:relic]] relíquias e [[sublimations:epic]] épicas. O otimizador dá um número às que mudam as suas características, com ou sem condição sobre o build: [[sublimations:normal:counted]], [[sublimations:relic:counted]] e [[sublimations:epic:counted]], nessa ordem. As outras dependem do combate ou mudam algo que não é uma característica, e ele não tem um número honesto para elas. Elas ficam de fora, o que não quer dizer que sejam ruins.</p>
<p>Ele também supõe que você consegue qualquer uma, em qualquer nível que exista. Não sabemos quanto custam no seu servidor, então encare uma sublimação cara como uma meta. Para testar outras, abra o build no "Ateliê de encantamento": ele mostra como os seus totais mudam.</p>[[/if]]

<p><em>Quer saber como tudo isso é pesado? Leia <a href="[[link:wakfu-optimizer]]">como funciona o otimizador</a>. Depois, falta distribuir <a href="[[link:wakfu-aptitudes]]">seus pontos de habilidades</a>.</em></p>
''',
            },
            'de': {
                'slug': 'wakfu-verzauberung-und-sublimationen',
                'title': 'Verzauberung und Sublimationen in Wakfu',
                'desc': 'Sockel, Farben, Splitter und Sublimationen in Wakfu: welche Rune wohin gehört, was jede Stufe kostet und wie eine Sublimation deine Sockel liest. Tabellen aus den Spieldaten.',
                'lead': 'Mit der Verzauberung (Enchantment) legst du bei deiner Ausrüstung selbst Hand an. Welche Rune in welchen Sockel gehört, was sie kostet und wie du eine Sublimation einsetzt, ohne Splitter zu verschwenden.',
                'body': '''
<h2>Das Prinzip in einer Minute</h2>
<p>Die meisten Ausrüstungsteile haben Sockel (Sockets), bis zu [[sockets]] pro Gegenstand. In einen Sockel kommt ein Effekt, den diese Seite Rune nennt, und Splitter (Shards) erhöhen seine Stufe. Die Farbe des Sockels bestimmt, welche Runen hineinpassen: rot, grün oder blau. Der weiße, runde Sockel nimmt alle.</p>
<p>Obendrauf können drei Sockel in der richtigen Reihenfolge eine Sublimation tragen, einen zusätzlichen Bonus für den ganzen Charakter. Im Spiel machst du das alles an einem "Enchantment Workshop".</p>
<p>Wakfu gibt es nicht auf Deutsch, deshalb stehen die Namen der Runen und Sublimationen hier wie im englischen Client.</p>

<h2>Welche Rune wohin gehört</h2>
<p>Jede Rune hat ihre Farbe, und jede zählt auf einer oder zwei Arten von Gegenständen doppelt. Das solltest du dir als Erstes merken, denn es kostet nichts:</p>
[[table:runes]]
<p>Zu zwei dieser Runen gibt es in den Daten, die wir lesen, keinen passenden Wert. Die Seite kann sie also nicht zählen, und das sagt sie lieber, als sich eine Zahl auszudenken.</p>

<h2>Was eine Stufe kostet</h2>
<p>Eine Rune geht bis Stufe [[tiers]], aber die Grenze setzt der Gegenstand: Einer mit niedriger Stufe trägt keine hohe Rune. Und der Preis zieht schnell an:</p>
[[table:tiers]]
<p>Die letzte Stufe allein macht [[last_step]] der Rechnung aus. Bei einem Teil, das du in ein paar Stufen ersetzt, kostet es dich wenig, ein oder zwei Stufen früher aufzuhören, und du sparst den größten Teil.</p>

<h2>Ein Beispiel mit Zahlen</h2>
<p>Du bist Stufe [[example:item_level]], spielst auf Entfernung und hast zwei Teile deiner Stufe: einen Gürtel (Belt) und einen Umhang (Cloak). Beide vertragen Runen bis Stufe [[tier:200]], das sind [[shards_for:200]] Splitter pro Sockel.</p>
<ul>
<li>[[rune_name:27098]] in einem roten Sockel bringt [[rune:27098:200:BELT]] auf dem Gürtel, weil die Rune dort verdoppelt wird, und nur [[rune:27098:200:BACK]] auf dem Umhang.</li>
<li>Auf dem Umhang bringt [[rune_name:27094]] in einem blauen Sockel [[rune:27094:200:BACK]] und schlägt damit die rote Rune.</li>
</ul>
<p>Gleich viele Splitter, ein Drittel mehr auf dem Umhang und das Doppelte auf dem Gürtel, nur weil der Platz stimmt. Fang also mit den verdoppelten Runen an und schau dann, welche Farben du hast.</p>

<h2>Sockel ändern</h2>
<p>Das sagt die Hilfe im Spiel dazu:</p>
<ul>
<li>Opferst du einen identischen Gegenstand, bekommst du [[charges]] Ladungen. Eine Ladung ändert die Anzahl der Sockel, ihre Farben oder ihre Reihenfolge. Du kannst diesen Gegenstand auch gegen einen zusätzlichen Sockel tauschen, garantiert, in beliebiger Farbe.</li>
<li>Die Anzahl der Sockel sinkt nie.</li>
<li>Sobald ein Sockel mit Splittern verzaubert ist, kannst du die Farben nicht mehr neu würfeln. Die Reihenfolge schon.</li>
<li>Ein leerer Sockel lässt sich einzeln umfärben, wird dabei aber nie weiß. Und wenn du alle Farben neu würfelst, ist Weiß die seltenste.</li>
<li>Senkst du die Stufe einer Rune, bekommst du [[refund]] der Splitter zurück, und sie gegen eine andere zu tauschen kostet nichts.</li>
</ul>
<p>Du gehst also immer gleich vor: erst die Anzahl der Sockel, dann die Farben, dann ihre Reihenfolge. Splitter und Sublimation kommen zum Schluss, wenn das alles steht.</p>

[[if:sublimations]]<h2>Wie eine Sublimation deine Sockel liest</h2>
<p>Eine Sublimation verlangt drei Farben in einer festen Reihenfolge, direkt nebeneinander. Ein Gegenstand mit vier Sockeln gibt ihr zwei Möglichkeiten zu passen. Weiß steht für jede Farbe. [[state:6026]] zum Beispiel will [[pattern:6026]]:</p>
[[table:pattern:6026]]
<p>Ein Gegenstand trägt nur eine Sublimation dieser Art. Sobald sie sitzt, lassen sich weder Farben noch Reihenfolge neu würfeln. Entfernst oder ersetzt du sie, ist sie endgültig weg. Schau dir die Reihenfolge also lieber zweimal an.</p>

<h2>Stufen addieren sich, bis zu einer Grenze</h2>
<p>Dieselbe Sublimation auf mehreren Gegenständen zählt ihre Stufen zusammen, bis die höchste Stufe erreicht ist. Wieder mit [[state:6026]]:</p>
[[table:stack:6026]]
<p>Jenseits der Grenze bringt ein weiteres Exemplar gar nichts. Dieser Gegenstand hat etwas Besseres verdient.</p>

<h2>Die, die immer wirken</h2>
<p>Viele Sublimationen hängen vom Kampf ab: von deinem Leben, deiner Position, der Runde. Diese hier geben Werte ganz ohne Bedingung und lassen sich deshalb am leichtesten einplanen. Achte nur auf die, die dafür etwas wegnehmen:</p>
[[table:sublimations]]
<p>Die Tabelle zeigt, was die Seite als Wert lesen kann. Steht in der Beschreibung im Spiel noch mehr, gilt das Spiel.</p>

<h2>Relikt- und epische Sublimationen</h2>
<p>Die verlangen keine Farben und kommen zu einer Sublimation mit drei Farben dazu. Ein Gegenstand der Seltenheit [[rarity:5]] nimmt eine Relikt-Sublimation, einer der Seltenheit [[rarity:7]] eine epische. Du trägst von beiden Arten höchstens eine Sublimation, such diese zwei also für den ganzen Build aus.</p>

<h2>Was die Seite zählt</h2>
<p>In den Daten stehen [[sublimations:normal]] Sublimationen mit drei Farben, [[sublimations:relic]] Relikt-Sublimationen und [[sublimations:epic]] epische. Der Optimierer rechnet mit denen, die deine Werte ändern, ob mit oder ohne Bedingung an den Build: [[sublimations:normal:counted]], [[sublimations:relic:counted]] und [[sublimations:epic:counted]] davon. Die übrigen hängen vom Kampf ab oder ändern etwas, das kein Wert ist, und eine ehrliche Zahl hat er für sie nicht. Er lässt sie weg, was nicht heißt, dass sie schlecht sind.</p>
<p>Er geht außerdem davon aus, dass du jede bekommen kannst, in jeder Stufe, die es gibt. Was sie auf deinem Server kosten, wissen wir nicht. Sieh eine teure Sublimation also als Ziel. Willst du andere ausprobieren, öffne den Build in der "Verzauberungswerkstatt": Sie zeigt, wie sich deine Summen ändern.</p>[[/if]]

<p><em>Du willst wissen, wie das alles gewichtet wird? Lies, <a href="[[link:wakfu-optimizer]]">wie der Optimierer funktioniert</a>. Danach fehlen nur noch <a href="[[link:wakfu-aptitudes]]">deine Eigenschaftspunkte</a>.</em></p>
''',
            },
        },
    },
    'wakfu-aptitudes': {
        'published': '2026-12-21',
        'i18n': {
            'en': {
                'slug': 'wakfu-characteristics-guide',
                'title': 'Wakfu characteristics: where to put your points',
                'desc': 'Points per level, what each Wakfu characteristic gives, and worked examples: HP or resistance, one more AP or more damage, critical hit or critical mastery.',
                'lead': 'Points come with almost every level, and it is easy to spread them without thinking. Here is what each one gives, and the few comparisons that settle most of your choices.',
                'body': '''
<h2>Five categories, five separate budgets</h2>
<p>From level 2, every level gives at least one point, always for a set category. There are five, and a point earned in one cannot be spent in another. So the question is never "[[category:3]] or [[category:4]]?" but "what do I take inside [[category:3]]?". This is how many you have:</p>
[[table:points]]
<p>[[category:6]] points are rare: they come at levels [[major_levels]]. Each choice there can be taken once.</p>

<h2>What each point gives</h2>
<p>At level [[top]], with every point available:</p>
[[table:aptitudes]]
<p>An asterisk marks what the site's optimizer gives no worth to, or only in part.</p>

<h2>[[category:2]]: life first, then resistance</h2>
<p>Percent HP adds to the percent HP you already have, so each point is felt a little less than the one before. Resistance always takes the same share of what is left. Compare 10 points in each, on what your life can absorb:</p>
[[table:intelligence]]
<p>With little percent HP, take life. Once you have plenty, the resistance points pull ahead. There are only [[most:16]] of those, so in the end you will probably take both.</p>

<h2>[[category:3]]: the mastery that matches your range</h2>
<p>[[ability:26]] and [[ability:30]] give [[per_point:30]] per point, against [[per_point:23]] for [[ability:23]]. But they stop at [[most:30]] points, and they only count at their own range. If you always hit from a distance, filling that one first and putting the rest in the elemental one gives [[spread:distance]] mastery at level [[top]]. All in the elemental one gives [[spread:elemental]].</p>
<p>Stay with the elemental one if you keep switching between melee and distance. Points in [[ability:31]] add life and no damage: with the whole category in there, a bare level [[top]] character goes from [[life]] to [[life:flat]] HP.</p>

<h2>[[category:4]]: the one you decide yourself</h2>
<p>Lock is there to hold an enemy next to you, dodge to get away from one. The data we read does not give the exact rule, so no figure here tells you how often you get stuck. Neither adds damage. By default, lock counts a little for tanks and hindrance, dodge for positioning, and neither for a damage role. In PvP, dodge gets an extra weight of [[pvp_dodge]] in every role. If you play damage, choose by what annoys you most in your fights.</p>

<h2>[[category:5]]: critical hits before critical mastery</h2>
<p>Take a character with [[example:mastery]] mastery, [[example:critical_mastery]] critical mastery and [[example_chance]] critical hit chance. What does an average hit gain?</p>
[[table:fortune]]
<p>[[ability:9]] is the clear winner here, and it stops at [[most:9]] points. What is left can go to critical mastery if you crit often, to [[ability:12]] if you really do hit from behind, or to [[ability:10]] if you take the hits.</p>

<h2>[[category:6]]: AP or damage?</h2>
<p>One more AP is worth more when you have few of them. Here is what each option adds to a turn where you spend everything, for a character with no other bonus to damage inflicted:</p>
[[table:major]]
<p>Two things the table does not show. An AP only counts if a spell can use it: going from an awkward total to one that fits your spells is worth more than the average. And [[ability:8]] adds to your other bonuses of the same kind, so it weighs less if you already have some. The optimizer checks both on your real spells.</p>
<p>Remember the ceiling too: out of combat, AP stop at [[cap:AP]]. Movement and range have no damage figure, but a hit you cannot place is worth zero.</p>

<h2>What the optimizer does with your points</h2>
<p>It spreads them at the same time as it picks the gear, category by category, and never above the limits in the table. Points and gear answer each other: a set full of critical hits changes what [[category:5]] should hold. If your points are already placed and you want to keep them, open "More options" on the creation page, choose "By hand" under "Characteristic points" and enter them: the gear is then picked around your points.</p>
<p>These it cannot weigh, or only in part: [[unweighed]]. If your class lives on one of them, trust your experience over the tool.</p>

<h2>Changed your mind?</h2>
<p>In game, a "Characteristics Reset" resets one characteristics page, and a "Scroll of Absolution" resets them all. We do not know what they cost on your server, so plan your points before you use one.</p>

<p><em>Points placed? Next come <a href="[[link:wakfu-enchantment]]">sockets and sublimations</a>. And if you wonder what "worth" means here, read <a href="[[link:wakfu-optimizer]]">how the optimizer works</a>.</em></p>
''',
            },
            'fr': {
                'slug': 'aptitudes-wakfu-ou-mettre-ses-points',
                'title': 'Aptitudes Wakfu : où mettre tes points',
                'desc': 'Points par niveau, ce que donne chaque aptitude de Wakfu, et des exemples chiffrés : PV ou résistance, un PA de plus ou des dégâts, coup critique ou maîtrise critique.',
                'lead': "Presque chaque niveau te donne des points, et on les éparpille facilement sans réfléchir. Voilà ce que donne chacun, et les quelques comparaisons qui règlent la plupart de tes choix.",
                'body': '''
<h2>Cinq catégories, cinq budgets séparés</h2>
<p>À partir du niveau 2, chaque niveau donne au moins un point, toujours dans une catégorie fixée d'avance. Il y en a cinq, et un point gagné dans l'une ne se dépense pas dans une autre. La question n'est donc jamais "[[category:3]] ou [[category:4]] ?", mais "qu'est-ce que je prends dans [[category:3]] ?". Voilà ce que tu as à placer :</p>
[[table:points]]
<p>Les points [[category:6]] sont rares : ils arrivent aux niveaux [[major_levels]]. Chaque choix ne s'y prend qu'une fois.</p>

<h2>Ce que donne chaque point</h2>
<p>Au niveau [[top]], avec tous les points disponibles :</p>
[[table:aptitudes]]
<p>L'astérisque signale ce que l'optimiseur du site ne valorise pas, ou seulement en partie.</p>

<h2>[[category:2]] : la vie d'abord, la résistance ensuite</h2>
<p>Le pourcentage de PV s'ajoute à celui que tu as déjà, donc chaque point se sent un peu moins que le précédent. La résistance, elle, enlève toujours la même part de ce qui reste. Compare 10 points dans l'un et dans l'autre, sur ce que ta vie peut encaisser :</p>
[[table:intelligence]]
<p>Avec peu de pourcentage de PV, prends la vie. Quand tu en as beaucoup, les points de résistance passent devant. Il n'y en a que [[most:16]], alors tu finiras sans doute par prendre les deux.</p>

<h2>[[category:3]] : la maîtrise qui va avec ta distance</h2>
<p>[[ability:26]] et [[ability:30]] donnent [[per_point:30]] par point, contre [[per_point:23]] pour [[ability:23]]. Mais elles s'arrêtent à [[most:30]] points et ne comptent qu'à leur distance. Si tu tapes toujours de loin, remplir d'abord celle-là et mettre le reste dans l'élémentaire donne [[spread:distance]] de maîtrise au niveau [[top]]. Tout dans l'élémentaire en donne [[spread:elemental]].</p>
<p>Reste sur l'élémentaire si tu passes ton temps à alterner entre mêlée et distance. Mettre tes points en [[ability:31]] donne de la vie et aucun dégât : avec toute la catégorie dedans, un personnage nu de niveau [[top]] passe de [[life]] à [[life:flat]] PV.</p>

<h2>[[category:4]] : c'est toi qui décides</h2>
<p>Le tacle sert à garder un ennemi à côté de toi, l'esquive à lui échapper. Les données qu'on lit ne donnent pas la règle exacte, donc aucun chiffre ici ne te dira combien de fois tu restes bloqué. Aucun des deux n'ajoute de dégâts. Au départ, le tacle compte un peu pour le tank et l'entrave, l'esquive pour le placement, et aucun des deux dans un rôle de dégâts. En JcJ, le poids de l'esquive augmente de [[pvp_dodge]] pour tous les rôles. Si tu joues dégâts, choisis selon ce qui t'agace le plus en combat.</p>

<h2>[[category:5]] : le coup critique avant la maîtrise critique</h2>
<p>Prends un personnage à [[example:mastery]] de maîtrise, [[example:critical_mastery]] de maîtrise critique et [[example_chance]] de coup critique. Que gagne un coup moyen ?</p>
[[table:fortune]]
<p>[[ability:9]] gagne largement ici, et s'arrête à [[most:9]] points. Le reste peut aller en maîtrise critique si tu critiques souvent, en [[ability:12]] si tu tapes vraiment dans le dos, ou en [[ability:10]] si c'est toi qui prends les coups.</p>

<h2>[[category:6]] : PA ou dégâts ?</h2>
<p>Un PA de plus vaut d'autant plus que tu en as peu. Voilà ce qu'ajoute chaque option à un tour où tu dépenses tout, pour un personnage sans autre bonus de dommages infligés :</p>
[[table:major]]
<p>Deux choses que le tableau ne montre pas. Un PA ne compte que si un sort peut s'en servir : passer d'un total bancal à un total qui colle à tes sorts vaut plus que la moyenne. Et [[ability:8]] s'ajoute à tes autres bonus du même genre, donc il pèse moins si tu en as déjà. L'optimiseur vérifie les deux sur tes vrais sorts.</p>
<p>N'oublie pas non plus le plafond : hors combat, les PA s'arrêtent à [[cap:AP]]. Le mouvement et la portée n'ont pas de chiffre de dégâts, mais un coup que tu ne peux pas placer vaut zéro.</p>

<h2>Ce que l'optimiseur fait de tes points</h2>
<p>Il les répartit en même temps qu'il choisit l'équipement, catégorie par catégorie, sans jamais dépasser les limites du tableau. Les points et l'équipement se répondent : un set plein de coups critiques change ce qu'il faut mettre en [[category:5]]. Si tes points sont déjà placés et que tu veux les garder, ouvre "Plus d'options" sur la page de création, choisis "À la main" sous "Aptitudes" et entre-les : l'équipement est alors choisi autour de tes points.</p>
<p>Voici les aptitudes qu'il ne sait pas peser, ou seulement en partie : [[unweighed]]. Si ta classe vit de l'une d'elles, fie-toi à ton expérience plutôt qu'à l'outil.</p>

<h2>Tu as changé d'avis ?</h2>
<p>En jeu, l'objet "Réinitialisation d'aptitudes" remet à zéro une seule page d'aptitudes. Le "Parchemin d'Absolution" les réinitialise toutes. On ne sait pas ce qu'ils coûtent sur ton serveur, alors prépare ta répartition avant d'en utiliser un.</p>

<p><em>Tes points sont placés ? La suite, ce sont <a href="[[link:wakfu-enchantment]]">les châsses et les sublimations</a>. Et si tu te demandes ce que "valoir" veut dire ici, lis <a href="[[link:wakfu-optimizer]]">comment fonctionne l'optimiseur</a>.</em></p>
''',
            },
            'es': {
                'slug': 'caracteristicas-de-wakfu-donde-poner-los-puntos',
                'title': 'Características de Wakfu: dónde poner tus puntos',
                'desc': 'Puntos por nivel, qué da cada característica de Wakfu y ejemplos con números: PdV o resistencia, un PA más o daños, golpe crítico o dominio crítico.',
                'lead': 'Casi todos los niveles te dan puntos, y es fácil repartirlos sin pensar. Aquí tienes lo que da cada uno y las pocas comparaciones que resuelven casi todas tus dudas.',
                'body': '''
<h2>Cinco categorías, cinco presupuestos</h2>
<p>A partir del nivel 2, cada nivel da al menos un punto, siempre en una categoría ya fijada. Hay cinco, y un punto ganado en una no se gasta en otra. Por eso la pregunta nunca es "¿[[category:3]] o [[category:4]]?", sino "¿qué elijo dentro de [[category:3]]?". Esto es lo que tienes para repartir:</p>
[[table:points]]
<p>Los puntos de [[category:6]] son escasos: llegan en los niveles [[major_levels]]. Ahí cada opción se elige una sola vez.</p>

<h2>Lo que da cada punto</h2>
<p>A nivel [[top]], con todos los puntos disponibles:</p>
[[table:aptitudes]]
<p>El asterisco marca lo que el optimizador del sitio no valora, o solo en parte.</p>

<h2>[[category:2]]: primero vida, luego resistencia</h2>
<p>El porcentaje de PdV se suma al que ya tienes, así que cada punto se nota un poco menos que el anterior. La resistencia, en cambio, siempre quita la misma parte de lo que queda. Compara 10 puntos en cada cosa, según lo que aguanta tu vida:</p>
[[table:intelligence]]
<p>Si tienes poco porcentaje de PdV, elige vida. Cuando ya tienes mucho, los puntos de resistencia se ponen por delante. Solo hay [[most:16]], así que lo normal es acabar poniendo puntos en las dos cosas.</p>

<h2>[[category:3]]: el dominio de tu distancia</h2>
<p>[[ability:26]] y [[ability:30]] dan [[per_point:30]] por punto, frente a [[per_point:23]] de [[ability:23]]. Pero se quedan en [[most:30]] puntos y solo cuentan a su distancia. Si siempre pegas de lejos, llenar primero ese y poner el resto en el elemental da [[spread:distance]] de dominio a nivel [[top]]. Todo en el elemental da [[spread:elemental]].</p>
<p>Quédate con el elemental si vas cambiando todo el rato entre melé y distancia. Poner puntos en [[ability:31]] da vida y nada de daños: con la categoría entera ahí, un personaje desnudo de nivel [[top]] pasa de [[life]] a [[life:flat]] PdV.</p>

<h2>[[category:4]]: aquí decides tú</h2>
<p>El placaje sirve para retener a un enemigo a tu lado, y la esquiva para escaparte de él. Los datos que leemos no dan la regla exacta, así que aquí ningún número te dirá cuántas veces te quedas atrapado. Ninguno de los dos suma daños. De entrada, el placaje cuenta un poco para el tanque y la traba, la esquiva para el posicionamiento y ninguno para el rol de daños. En JcJ, la esquiva suma un peso de [[pvp_dodge]] en todos los roles. Si juegas a daños, elige según lo que más rabia te dé en combate.</p>

<h2>[[category:5]]: golpe crítico antes que dominio crítico</h2>
<p>Imagina un personaje con [[example:mastery]] de dominio, [[example:critical_mastery]] de dominio crítico y un [[example_chance]] de golpe crítico. ¿Cuánto gana un golpe medio?</p>
[[table:fortune]]
<p>[[ability:9]] gana aquí con diferencia, y se queda en [[most:9]] puntos. Lo que sobre puede ir a dominio crítico si haces muchos críticos, a [[ability:12]] si de verdad pegas por la espalda, o a [[ability:10]] si eres tú quien recibe los golpes.</p>

<h2>[[category:6]]: ¿PA o daños?</h2>
<p>Un PA más vale más cuantos menos tengas. Esto es lo que añade cada opción a un turno en el que lo gastas todo, para un personaje sin más bonus de daños infligidos:</p>
[[table:major]]
<p>Dos cosas que la tabla no enseña. Un PA solo cuenta si algún hechizo puede usarlo: pasar de un total incómodo a uno que cuadra con tus hechizos vale más que la media. Y [[ability:8]] se suma a tus otros bonus del mismo tipo, así que pesa menos si ya tienes. El optimizador comprueba las dos cosas con tus hechizos de verdad.</p>
<p>Acuérdate también del techo: fuera de combate, los PA se quedan en [[cap:AP]]. El movimiento y el alcance no tienen una cifra de daños, pero un golpe que no puedes dar vale cero.</p>

<h2>Qué hace el optimizador con tus puntos</h2>
<p>Los reparte a la vez que elige el equipo, categoría por categoría y sin pasarse nunca de los límites de la tabla. Los puntos y el equipo dependen unos de otros: un set lleno de críticos cambia lo que conviene poner en [[category:5]]. Si ya tienes los puntos puestos y quieres dejarlos así, abre "Más opciones" en la página de creación, elige "A mano" en "Puntos de características" y escríbelos: el equipo se elige entonces a partir de tus puntos.</p>
<p>Estas características no las sabe pesar, o solo en parte: [[unweighed]]. Si tu clase vive de alguna de ellas, fíate de tu experiencia antes que de la herramienta.</p>

<h2>¿Has cambiado de idea?</h2>
<p>En el juego, un "Reinicio de características" reinicia una sola página de características, y un "Pergamino de absolución" las reinicia todas. No sabemos cuánto cuestan en tu servidor, así que piensa el reparto antes de usar uno.</p>

<p><em>¿Puntos colocados? Ahora tocan <a href="[[link:wakfu-enchantment]]">los engarces y las sublimaciones</a>. Y si te preguntas qué quiere decir "valer" aquí, lee <a href="[[link:wakfu-optimizer]]">cómo funciona el optimizador</a>.</em></p>
''',
            },
            'pt': {
                'slug': 'habilidades-de-wakfu-onde-colocar-os-pontos',
                'title': 'Habilidades de Wakfu: onde colocar seus pontos',
                'desc': 'Pontos por nível, o que cada habilidade de Wakfu dá e exemplos com números: PV ou resistência, um PA a mais ou danos, golpe crítico ou domínio de crítico.',
                'lead': 'Quase todo nível dá pontos, e é fácil espalhar tudo sem pensar. Veja o que cada um dá e as poucas comparações que resolvem quase todas as suas escolhas.',
                'body': '''
<h2>Cinco categorias, cinco orçamentos separados</h2>
<p>A partir do nível 2, cada nível dá pelo menos um ponto, sempre em uma categoria já definida. São cinco, e um ponto ganho em uma não pode ser gasto em outra. Então a pergunta nunca é "[[category:3]] ou [[category:4]]?", e sim "o que eu pego dentro de [[category:3]]?". É isto que você tem para distribuir:</p>
[[table:points]]
<p>Os pontos da categoria [[category:6]] são raros: chegam nos níveis [[major_levels]]. Ali, cada opção só pode ser escolhida uma vez.</p>

<h2>O que cada ponto dá</h2>
<p>No nível [[top]], com todos os pontos disponíveis:</p>
[[table:aptitudes]]
<p>O asterisco marca o que o otimizador do site não valoriza, ou só em parte.</p>

<h2>[[category:2]]: vida primeiro, resistência depois</h2>
<p>A porcentagem de PV se soma à que você já tem, então cada ponto faz um pouco menos de diferença que o anterior. Já a resistência sempre tira a mesma parte do que sobra. Compare 10 pontos em cada uma, olhando para o que a sua vida aguenta:</p>
[[table:intelligence]]
<p>Com pouca porcentagem de PV, pegue vida. Quando você já tem bastante, os pontos de resistência passam na frente. São só [[most:16]], então no fim você provavelmente vai pegar os dois.</p>

<h2>[[category:3]]: o domínio da sua distância</h2>
<p>[[ability:26]] e [[ability:30]] dão [[per_point:30]] por ponto, contra [[per_point:23]] de [[ability:23]]. Só que param em [[most:30]] pontos e só contam na distância deles. Se você sempre bate de longe, encher esse primeiro e colocar o resto no elementar dá [[spread:distance]] de domínio no nível [[top]]. Tudo no elementar dá [[spread:elemental]].</p>
<p>Fique com o elementar se você vive alternando entre perto e longe. Colocar pontos em [[ability:31]] dá vida e nenhum dano: com a categoria inteira ali, um personagem sem equipamento de nível [[top]] vai de [[life]] a [[life:flat]] PV.</p>

<h2>[[category:4]]: aqui quem decide é você</h2>
<p>O bloqueio serve para segurar um inimigo ao seu lado, e a esquiva para escapar dele. Os dados que lemos não trazem a regra exata, então nenhum número aqui vai dizer quantas vezes você fica preso. Nenhum dos dois soma danos. De início, o bloqueio conta um pouco para tanque e entrave, a esquiva para posicionamento e nenhum dos dois para a função de danos. No PvP, a esquiva ganha um peso extra de [[pvp_dodge]] em todas as funções. Se você joga de dano, escolha pelo que mais incomoda nos seus combates.</p>

<h2>[[category:5]]: golpe crítico antes de domínio de crítico</h2>
<p>Imagine um personagem com [[example:mastery]] de domínio, [[example:critical_mastery]] de domínio de crítico e [[example_chance]] de golpe crítico. Quanto ganha um golpe médio?</p>
[[table:fortune]]
<p>[[ability:9]] ganha com folga aqui, e para em [[most:9]] pontos. O resto pode ir para domínio de crítico se você dá muitos críticos, para [[ability:12]] se você bate mesmo pelas costas, ou para [[ability:10]] se é você quem leva os golpes.</p>

<h2>[[category:6]]: PA ou danos?</h2>
<p>Um PA a mais vale mais quando você tem poucos. Veja o que cada opção acrescenta a um turno em que você gasta tudo, para um personagem sem outro bônus de danos infligidos:</p>
[[table:major]]
<p>Duas coisas que a tabela não mostra. Um PA só conta se algum feitiço puder usá-lo: sair de um total quebrado para um que combina com os seus feitiços vale mais que a média. E [[ability:8]] se soma aos seus outros bônus do mesmo tipo, então pesa menos se você já tem algum. O otimizador confere as duas coisas com os seus feitiços de verdade.</p>
<p>Lembre também do teto: fora de combate, os PA param em [[cap:AP]]. Movimento e alcance não têm um número de danos, mas um golpe que você não consegue dar vale zero.</p>

<h2>O que o otimizador faz com os seus pontos</h2>
<p>Ele distribui os pontos ao mesmo tempo em que escolhe o equipamento, categoria por categoria e sem nunca passar dos limites da tabela. Pontos e equipamento dependem um do outro: um set cheio de críticos muda o que vale a pena colocar em [[category:5]]. Se os seus pontos já estão colocados e você quer manter assim, abra "Mais opções" na página de criação, escolha "À mão" em "Habilidades" e digite-os: o equipamento é escolhido a partir dos seus pontos.</p>
<p>Estas habilidades ele não sabe pesar, ou só em parte: [[unweighed]]. Se a sua classe vive de uma delas, confie mais na sua experiência do que na ferramenta.</p>

<h2>Mudou de ideia?</h2>
<p>No jogo, uma "Reinicialização de Habilidades" reinicializa uma só página de habilidades, e um "Pergaminho da Absolvição" reinicializa todas. Não sabemos quanto custam no seu servidor, então planeje a distribuição antes de usar um deles.</p>

<p><em>Pontos no lugar? Agora vêm <a href="[[link:wakfu-enchantment]]">os engastes e as sublimações</a>. E, se você quer saber o que "valer" significa aqui, leia <a href="[[link:wakfu-optimizer]]">como funciona o otimizador</a>.</em></p>
''',
            },
            'de': {
                'slug': 'wakfu-eigenschaftspunkte-verteilen',
                'title': 'Wakfu-Eigenschaften: wohin mit deinen Punkten',
                'desc': 'Punkte pro Stufe, was jede Eigenschaft (Characteristics) in Wakfu bringt, und Beispiele mit Zahlen: HP oder Resistance, ein AP mehr oder Schaden, Critical Hit oder Critical Mastery.',
                'lead': 'Fast jede Stufe gibt dir Punkte, und schnell sind sie gedankenlos verteilt. Hier steht, was jeder bringt, und welche paar Vergleiche die meisten Entscheidungen klären.',
                'body': '''
<h2>Fünf Kategorien, fünf getrennte Budgets</h2>
<p>Ab Stufe 2 bringt jede Stufe mindestens einen Punkt für die Eigenschaften (im Client "Characteristics"), immer in einer festgelegten Kategorie. Fünf gibt es, und ein Punkt aus der einen lässt sich nicht in einer anderen ausgeben. Die Frage ist also nie "[[category:3]] oder [[category:4]]?", sondern "was nehme ich innerhalb von [[category:3]]?". So viele hast du:</p>
[[table:points]]
<p>Punkte in [[category:6]] sind selten: Es gibt sie auf den Stufen [[major_levels]]. Jede Wahl geht dort nur einmal.</p>
<p>Wakfu ist nicht auf Deutsch übersetzt, die Namen stehen hier deshalb auf Englisch wie im Spiel.</p>

<h2>Was jeder Punkt bringt</h2>
<p>Auf Stufe [[top]], mit allen verfügbaren Punkten:</p>
[[table:aptitudes]]
<p>Ein Sternchen steht bei allem, was der Optimierer der Seite gar nicht oder nur teilweise bewertet.</p>

<h2>[[category:2]]: erst Leben, dann Resistance</h2>
<p>% HP kommen zu den Prozenten dazu, die du schon hast, jeder Punkt ist also etwas weniger spürbar als der davor. Resistance nimmt dagegen immer denselben Anteil von dem weg, was übrig ist. Vergleiche 10 Punkte hier und dort, gemessen daran, was dein Leben aushält:</p>
[[table:intelligence]]
<p>Hast du wenig % HP, nimm Leben. Hast du schon viel davon, ziehen die Punkte in Resistance vorbei. Davon gibt es nur [[most:16]], am Ende nimmst du also wahrscheinlich beides.</p>

<h2>[[category:3]]: die Mastery für deine Entfernung</h2>
<p>[[ability:26]] und [[ability:30]] bringen [[per_point:30]] pro Punkt, [[ability:23]] nur [[per_point:23]]. Dafür ist bei [[most:30]] Punkten Schluss, und sie zählen nur auf ihrer Entfernung. Wenn du immer aus der Ferne angreifst, steigere zuerst Distance Mastery bis zum Maximum und steck die übrigen Punkte in Elemental Mastery. So erreichst du auf Stufe [[top]] insgesamt [[spread:distance]] Mastery. Alles in Elemental Mastery ergibt [[spread:elemental]].</p>
<p>Bleib bei Elemental Mastery, wenn du ständig zwischen Nah- und Fernkampf wechselst. Punkte in [[ability:31]] bringen Leben und keinen Schaden: Steckt die ganze Kategorie darin, kommt ein nackter Charakter der Stufe [[top]] von [[life]] auf [[life:flat]] HP.</p>

<h2>[[category:4]]: hier entscheidest du</h2>
<p>Mit Lock hältst du einen Gegner neben dir fest, mit Dodge entkommst du ihm. Die genaue Regel steht nicht in den Daten, die wir lesen, also sagt dir hier keine Zahl, wie oft du festhängst. Schaden bringt beides nicht. Anfangs zählt Lock ein wenig bei Tank und Behinderung, Dodge bei der Positionierung und beides nicht in der Schadensrolle. Im PvP steigt das Gewicht von Dodge in jeder Rolle um [[pvp_dodge]]. Spielst du Schaden, dann entscheide danach, was dich im Kampf am meisten nervt.</p>

<h2>[[category:5]]: Critical Hit vor Critical Mastery</h2>
<p>Nimm einen Charakter mit [[example:mastery]] Mastery, [[example:critical_mastery]] Critical Mastery und [[example_chance]] kritischer Trefferchance. Was gewinnt ein durchschnittlicher Treffer?</p>
[[table:fortune]]
<p>[[ability:9]] gewinnt hier deutlich und endet bei [[most:9]] Punkten. Der Rest kann in Critical Mastery gehen, wenn du oft kritisch triffst, in [[ability:12]], wenn du wirklich von hinten triffst, oder in [[ability:10]], wenn du die Schläge abbekommst.</p>

<h2>[[category:6]]: AP oder Schaden?</h2>
<p>Ein AP mehr ist umso mehr wert, je weniger du hast. Das bringt jede Wahl in einer Runde, in der du alles ausgibst, bei einem Charakter ohne weiteren Bonus auf "Damage inflicted":</p>
[[table:major]]
<p>Zwei Dinge zeigt die Tabelle nicht. Ein AP zählt nur, wenn ein Zauber ihn nutzen kann: Von einer krummen Summe auf eine zu kommen, die zu deinen Zaubern passt, ist mehr wert als der Durchschnitt. Und [[ability:8]] addiert sich zu deinen anderen Boni dieser Art, wiegt also weniger, wenn du schon welche hast. Der Optimierer prüft beides an deinen echten Zaubern.</p>
<p>Denk auch an die Obergrenze: Außerhalb des Kampfes ist bei [[cap:AP]] AP Schluss. Für Bewegung und Reichweite gibt es keine Schadenszahl, aber ein Treffer, den du nicht anbringen kannst, ist nichts wert.</p>

<h2>Was der Optimierer mit deinen Punkten macht</h2>
<p>Er verteilt sie, während er die Ausrüstung aussucht, Kategorie für Kategorie und nie über die Grenzen der Tabelle hinaus. Punkte und Ausrüstung hängen zusammen: Ein Set voller Critical Hit ändert, was in [[category:5]] gehört. Hast du deine Punkte schon verteilt und willst sie behalten, öffne auf der Erstellungsseite "Weitere Optionen", wähl unter "Eigenschaftspunkte" die Einstellung "Von Hand" und trag sie ein: Dann richtet sich die Ausrüstung nach deinen Punkten.</p>
<p>Das kann er nicht oder nur teilweise bewerten: [[unweighed]]. Lebt deine Klasse davon, dann trau deiner Erfahrung mehr als dem Werkzeug.</p>

<h2>Anders überlegt?</h2>
<p>Im Spiel setzt ein "Characteristics Reset" eine einzelne Seite mit Eigenschaften zurück, eine "Scroll of Absolution" alle. Was sie auf deinem Server kosten, wissen wir nicht. Plane deine Verteilung also, bevor du so etwas benutzt.</p>

<p><em>Punkte verteilt? Als Nächstes kommen <a href="[[link:wakfu-enchantment]]">Sockel und Sublimationen</a>. Und wenn du wissen willst, was hier "wert" heißt, lies, <a href="[[link:wakfu-optimizer]]">wie der Optimierer funktioniert</a>.</em></p>
''',
            },
        },
    },
}


def _block(key, language):
    texts = GUIDES[key]['i18n']
    return texts.get(language) or texts['en']


def slug_for(key, language):
    return _block(key, language)['slug']


def alternate_slugs(key):
    return {language: block['slug'] for language, block in GUIDES[key]['i18n'].items()}


def resolve_slug(slug):
    """(guide key, language) of a slug, (None, None) when no guide has it."""
    for key in ORDER:
        for language, other in alternate_slugs(key).items():
            if other == slug:
                return key, language
    return None, None


def list_guides(language):
    return [{'key': key, 'slug': slug_for(key, language), 'title': _block(key, language)['title'],
             'desc': _block(key, language)['desc']} for key in ORDER]


def get_guide(key, language):
    if key not in GUIDES:
        return None
    block = _block(key, language)
    return {'key': key, 'slug': block['slug'], 'published': GUIDES[key]['published'],
            'title': block['title'], 'desc': block['desc'],
            'lead': wakfu_guide_tables.fill(block['lead'], language),
            'body': wakfu_guide_tables.fill(block['body'], language),
            'alternates': alternate_slugs(key)}
