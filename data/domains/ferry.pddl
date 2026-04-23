(define (domain ferry)
  (:requirements :strips :typing :negative-preconditions)
  (:types
    car
    port)

  (:predicates
    (at       ?c - car   ?p - port)    ; car located at a port
    (in       ?c - car)               ; car on the ferry
    (at-ferry ?p - port)              ; ferry at a port
    (empty)                           ; ferry empty
  )

  (:action board
    :parameters (?c - car ?p - port)
    :precondition (and (at ?c ?p) (at-ferry ?p) (empty))
    :effect (and
      (not (at ?c ?p))
      (in ?c)
      (not (empty))
    )
  )

  (:action debark
    :parameters (?c - car ?p - port)
    :precondition (and (in ?c) (at-ferry ?p))
    :effect (and
      (not (in ?c))
      (at ?c ?p)
      (empty)
    )
  )

  (:action sail
    :parameters (?from - port ?to - port)
    :precondition (and (at-ferry ?from))
    :effect (and
      (not (at-ferry ?from))
      (at-ferry ?to)
    )
  )
)
