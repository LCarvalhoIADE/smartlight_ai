# SmartLight no5 (maquete), duas divisões

Versão 10, feita a partir da v9. Envia duas divisões por leitura: `sala` e `quarto`.

## Ligações

| Divisão | PIR (OUT) | LED (cátodo) |
|---|---|---|
| sala | GPIO27 | GPIO18 |
| quarto | GPIO25 | GPIO19 |

BH1750, OLED e INA219 partilham o I2C (SDA 21, SCL 22). A luz é medida uma vez e vale para as duas divisões.
Os LEDs ligam entre 3V3 (via INA219) e o GPIO, por isso acendem com o GPIO a LOW. O PWM está invertido no código (`LED_INVERTIDO 1`).

## Como gravar

1. Usar o `config.h` que o Diego já tem do no5 (traz o token e o Wi-Fi). Não é preciso mudar nada nele: as divisões e os pinos novos estão por omissão. O `config.h` não vem neste pacote de propósito.
2. Abrir `smartlight_no/smartlight_no.ino` com a pasta inteira, copiar o `config.h` para lá e gravar.

## O que deve ver no monitor série (115200)

- `SLFW:10`
- de 15 em 15 s: `sala=0/1 quarto=0/1 luz=... brilho=x/y corrente=... mA`
- `POST seq=... -> 200`
- Mexer no PIR da sala: `sala=1`, acende só o LED da sala. Mexer no do quarto: `quarto=1`, acende só o do quarto.
- 10 s sem movimento: o LED apaga.
- Se a luz da sala estiver forte (mais de 300 lux) os LEDs ficam apagados mesmo com presença. Tapar o BH1750 para testar.

## Corrente

O INA219 mede os dois LEDs juntos. O valor vai só na divisão `sala` (consumo combinado). Em `quarto` não vai corrente.

## Confirmar no servidor

```sql
SELECT divisao, COUNT(*) AS leituras FROM leituras WHERE no_id = 'no5' GROUP BY divisao;
```

Devem aparecer `sala` e `quarto`.

## Notas

- Só a sintaxe foi verificada (sem a placa). Se não compilar, enviar a mensagem de erro.
- Mantém OTA e atualização pelo servidor da v9, que continuam sem uso.
