package br.com.kipper.triagem.web;

import br.com.kipper.triagem.persistence.Store;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import java.util.*;

@RestController
@RequestMapping("/api/whatsapp/tickets")
public class WhatsAppTickets {
    private final Store store;
    public WhatsAppTickets(Store store) { this.store = store; }

    public record Owner(@NotNull @Pattern(regexp="wa-[0-9a-f]{64}") String customer,
                        @NotNull @Pattern(regexp="wa-[0-9a-f]{64}") String legacyCustomer) {}
    public record Closure(@Valid @NotNull Owner owner, @NotNull @Size(max=500) List<@NotNull UUID> tickets) {}
    public record Summary(String id, String status, String priority, String team) {}
    private static final String OWNED =
        "source='whatsapp-kipper' AND customer_id IN (?,?) AND archived_from_board=FALSE";

    @PostMapping("/status")
    public List<Summary> status(@Valid @RequestBody Owner owner) {
        return store.jdbc().query("SELECT id,status,priority,team FROM operational_board_tickets WHERE "
            + OWNED + " ORDER BY CASE WHEN status='CLOSED' THEN 1 ELSE 0 END,created_at DESC,id",
            (r,n) -> new Summary(r.getString("id"),r.getString("status"),r.getString("priority"),r.getString("team")),
            owner.customer(),owner.legacyCustomer());
    }

    @Transactional
    @PostMapping("/close")
    public Map<String,Integer> close(@Valid @RequestBody Closure request) {
        int closed=0;
        for(UUID id:new TreeSet<>(request.tickets())) {
            int changed=store.jdbc().update("UPDATE tickets SET status='CLOSED',updated_at=? WHERE id=? AND "
                + OWNED + " AND status<>'CLOSED' AND id IN (SELECT id FROM operational_board_tickets)",
                Store.now(),id.toString(),request.owner().customer(),request.owner().legacyCustomer());
            if(changed==1) {
                store.jdbc().update("INSERT INTO ticket_actions VALUES (?,?,?,?,?)",Store.id(),id.toString(),
                    "CLOSE", "Encerramento solicitado pelo titular no WhatsApp.",Store.now());
                closed++;
            }
        }
        return Map.of("closed",closed);
    }
}
