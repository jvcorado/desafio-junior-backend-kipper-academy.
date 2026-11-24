package br.com.kipper.triagem.domain;

import jakarta.validation.constraints.*;
import com.fasterxml.jackson.annotation.*;
import java.time.Instant;

public final class Models {
    private Models() {}
    public record Category(@JsonValue String name) {
        public static final Category BILLING = new Category("BILLING");
        public static final Category TECHNICAL = new Category("TECHNICAL");
        public static final Category OTHER = new Category("OTHER");
        @JsonCreator(mode = JsonCreator.Mode.DELEGATING)
        public Category {
            if (name == null || !name.matches("BILLING|TECHNICAL|OTHER|CAT_[a-f0-9]{16}"))
                throw new IllegalArgumentException("Categoria inválida");
        }
        @Override public String toString() { return name; }
    }
    public enum Priority { NORMAL, HIGH }
    public enum Team { FINANCE, TECHNICAL, REVIEW }
    public enum Status { RECEIVED, PROCESSING, REVIEW, READY, SENDING, FORWARDED, DELIVERY_FAILED, DELIVERY_UNKNOWN, CLOSED }
    public record Event(
        @NotBlank @Size(max=60) @Pattern(regexp="[a-zA-Z0-9_-]+") String source,
        @NotBlank @Size(max=160) String eventId,
        @NotBlank @Size(max=160) String ticketId,
        @NotBlank @Size(max=160) String customerId,
        @NotBlank @Size(max=120) String customerName,
        @NotBlank @Pattern(regexp="\\+[1-9][0-9]{7,14}", message="deve usar E.164, por exemplo +5511999999999") String whatsapp,
        @NotBlank(message="Escreva uma mensagem descrevendo o problema.") @Size(max=12000) String message,
        @NotNull Instant occurredAt,
        @JsonInclude(JsonInclude.Include.NON_NULL) Category selectedCategory) {
        public Event(String source, String eventId, String ticketId, String customerId, String customerName,
                     String whatsapp, String message, Instant occurredAt) {
            this(source, eventId, ticketId, customerId, customerName, whatsapp, message, occurredAt, null);
        }
    }
    public record Ticket(String id, String source, String ticketId, String customerId, String customerName,
        String whatsapp, String message, String occurredAt, String createdAt, String updatedAt,
        Status status, Category category, Priority priority, Team team, String explanation,
        String externalId, String externalUrl, String deliveryAdapter, Category selectedCategory) {}
    public record Policy(String id, Category category, String subject, String rule, Team team, int version, boolean active) {
        public Category classification() {
            return switch (team) { case FINANCE -> Category.BILLING; case TECHNICAL -> Category.TECHNICAL; case REVIEW -> Category.OTHER; };
        }
    }
    public record PolicyInput(Category category, @NotBlank @Size(max=160) String subject,
        @NotBlank @Size(max=3000) String rule, @NotNull Team team, @Min(1) Integer expectedVersion) {}
    public record Proposal(Category category, Priority priority, Team team, String explanation,
        Boolean sufficientInformation, Boolean productUnavailable, String evidence, String policyId, Integer policyVersion) {}
    public record Receipt(String ticketId, String outcome, String conflictId) {}
    public record Resolution(@NotBlank @Size(max=1000) String note,
        @Size(max=160) String newEventId, @Size(max=160) String newTicketId) {}
    public record Note(@NotBlank @Size(max=1000) String note) {}
}
