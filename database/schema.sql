CREATE TABLE IF NOT EXISTS nos (
  no_id VARCHAR(32) PRIMARY KEY,
  token_hash CHAR(64) NOT NULL,
  descricao VARCHAR(100) NULL,
  sensor_luz VARCHAR(16) NULL,
  latitude DECIMAL(5,2) NULL,
  longitude DECIMAL(5,2) NULL,
  fuso VARCHAR(40) NULL,
  pais CHAR(2) NULL
);
CREATE TABLE IF NOT EXISTS leituras (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  no_id VARCHAR(32) NOT NULL,
  boot_id BIGINT NOT NULL,
  seq BIGINT NOT NULL,
  divisao VARCHAR(32) NOT NULL,
  ts BIGINT NOT NULL,
  recebido_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  luz_raw INT NULL,
  luz_pct INT NULL,
  presenca TINYINT NOT NULL,
  led_pct INT NOT NULL,
  corrente_ma DECIMAL(6,1) NULL,
  modo VARCHAR(16) NOT NULL,
  UNIQUE KEY uq_leitura (no_id, boot_id, seq, divisao),
  KEY idx_no_ts (no_id, ts),
  KEY idx_no_div_id (no_id, divisao, id),
  FOREIGN KEY (no_id) REFERENCES nos(no_id)
);
CREATE TABLE IF NOT EXISTS acessos_falhados (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  quando TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  ip VARCHAR(45) NOT NULL,
  rota VARCHAR(16) NOT NULL,
  no_id VARCHAR(32) NULL,
  KEY idx_ip_quando (ip, quando)
);
CREATE TABLE IF NOT EXISTS previsoes (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  id_emissao VARCHAR(190) NOT NULL,
  no_id VARCHAR(32) NOT NULL,
  divisao VARCHAR(32) NOT NULL,
  data_alvo_local DATE NOT NULL,
  emissao_utc VARCHAR(20) NOT NULL,
  recebida_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  payload MEDIUMTEXT NOT NULL,
  UNIQUE KEY uq_emissao (id_emissao),
  KEY idx_no_div_alvo (no_id, divisao, data_alvo_local, emissao_utc),
  FOREIGN KEY (no_id) REFERENCES nos(no_id)
);
-- Sem nós por omissão. Cada nó é criado à mão, com o SHA-256 do seu token em token_hash.
