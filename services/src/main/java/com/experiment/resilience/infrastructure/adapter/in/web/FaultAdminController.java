package com.experiment.resilience.infrastructure.adapter.in.web;

import com.experiment.resilience.application.usecase.ServiceBUseCase;
import com.experiment.resilience.domain.model.FaultConfig;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Profile;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * Endpoint administrativo para injetar falhas no service-b.
 * DESLIGADO por padrão: só existe quando app.fault-admin.enabled=true.
 * Não é usado no teste sem falhas; fica pronto para um teste futuro.
 */
@RestController
@Profile("service-b")
@ConditionalOnProperty(name = "app.fault-admin.enabled", havingValue = "true")
public class FaultAdminController {

    private final ServiceBUseCase serviceBUseCase;

    public FaultAdminController(ServiceBUseCase serviceBUseCase) {
        this.serviceBUseCase = serviceBUseCase;
    }

    @PostMapping("/admin/fault")
    public Map<String, Object> configureFault(@RequestBody FaultRequest request) {
        if (Boolean.TRUE.equals(request.reset())) {
            serviceBUseCase.resetFault();
            return Map.of("status", "reset", "fault", serviceBUseCase.currentFault());
        }

        FaultConfig config = new FaultConfig(
                request.delayMs() != null ? request.delayMs() : 0,
                request.delayPercent() != null ? request.delayPercent() : 0,
                request.errorPercent() != null ? request.errorPercent() : 0,
                request.errorStatus() != null ? request.errorStatus() : 503,
                Boolean.TRUE.equals(request.down())
        );
        serviceBUseCase.configureFault(config);
        return Map.of("status", "configured", "fault", config);
    }

    @GetMapping("/admin/fault")
    public FaultConfig currentFault() {
        return serviceBUseCase.currentFault();
    }

    /**
     * Liga a falha por GET, para o orquestrador do experimento com falhas usar com um
     * simples "wget -qO-". A falha fica PARAMETRIZADA pelos query params:
     *   rate         porcentagem de requisições com erro (padrão: 100 = total)
     *   status       código HTTP do erro (padrão: 503)
     *   delayMs      atraso injetado, em ms (padrão: 0 = sem atraso)
     *   delayPercent porcentagem de requisições com atraso (padrão: 0)
     * Para a falha TOTAL deste experimento: /admin/fault/set?rate=100&status=503&delayMs=0
     * Para a passada PARCIAL (ex.: 30%), basta trocar rate=30.
     */
    @GetMapping("/admin/fault/set")
    public Map<String, Object> setFault(
            @RequestParam(defaultValue = "100") int rate,
            @RequestParam(defaultValue = "503") int status,
            @RequestParam(defaultValue = "0") int delayMs,
            @RequestParam(defaultValue = "0") int delayPercent) {
        FaultConfig config = new FaultConfig(delayMs, delayPercent, rate, status, false);
        serviceBUseCase.configureFault(config);
        return Map.of("status", "set", "fault", config);
    }

    /** Desliga a falha por GET (volta a FaultConfig.NONE). */
    @GetMapping("/admin/fault/reset")
    public Map<String, Object> resetFaultGet() {
        serviceBUseCase.resetFault();
        return Map.of("status", "reset", "fault", serviceBUseCase.currentFault());
    }

    /** Total de requisições que já chegaram ao service-b (para a multiplicação de tentativas). */
    @GetMapping("/admin/count")
    public Map<String, Object> count() {
        return Map.of("entradas", serviceBUseCase.entradas());
    }

    public record FaultRequest(
            Integer delayMs,
            Integer delayPercent,
            Integer errorPercent,
            Integer errorStatus,
            Boolean down,
            Boolean reset
    ) {}
}
