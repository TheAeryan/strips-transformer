(define (domain maze)

  (:requirements :typing :negative-preconditions)

  (:types position)

  (:predicates (connected ?p1 - position ?p2 - position)
               (at ?p - position)    
   )

(:action move
     :parameters (?from ?to - position)
     :precondition (and (connected ?from ?to)
			             (at ?from))
     :effect (and 
                (at ?to) 
                (not (at ?from)))
  )
)