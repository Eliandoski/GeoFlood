# Plan del experimento (escrito antes de ejecutar)

9 de diciembre de 2026. Entorno local. No toca producción, datos originales ni coordenadas, y no usa eventos de 2024-2026.

**Pregunta.** ¿Cambia el modelo si se excluyen los 27 registros de ubicación dudosa señalados por la auditoría?

| Elemento | Fijado |
|---|---|
| A | Modelo 3 tal cual (123 registros) |
| B | 123 menos los 27 de `coordenadas_historicas_dudosas.csv`. Las negativas salen del mismo proceso, a más de 200 m de los registros que quedan |
| Iguales en A y B | Variables, LightGBM (perfil `standard`), bloques de 1 km, **asignación de bloques a particiones de A**, franja de 250 m, 10 sorteos, semilla 42 |
| Evaluación propia | Cada escenario con sus positivas y negativas, como lo hace el sistema |
| **Evaluación común (la que decide)** | A y B puntúan **las mismas celdas**: las positivas que quedan en B y negativas lejos de los 123 registros, nunca vistas al entrenar esa partición |
| Control | 200 veces se quitan 6 celdas positivas **al azar** en lugar de las dudosas, y se mide igual |
| Variante secundaria | B conservando alrededor de los 27 registros la zona sin negativas |
| Mapas | Cortes de Jenks de **A** aplicados a los dos; los cortes propios de B se informan aparte |

**Criterio.** Se considera que el rendimiento es sensible si en la evaluación común la diferencia media de AUC (B menos A) supera 0,03 en valor absoluto, con el mismo signo en al menos 8 de 10 sorteos. El control dice si ese cambio es mayor que el de quitar celdas cualesquiera.

**Nada se ajusta después de ver los resultados.**
