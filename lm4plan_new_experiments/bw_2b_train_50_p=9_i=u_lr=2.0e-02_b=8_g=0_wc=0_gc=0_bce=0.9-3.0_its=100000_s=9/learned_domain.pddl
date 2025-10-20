(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 	(p4)
 	(p5)
 	(p6)
 	(p7)
 	(p8)
 	(p9)
 )

 (:action pick-up(0)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p5)
 		(p7))
 	:effect (and
 		(p4)
 		(p8)
 		(not (p1)))
 )

 (:action pick-up(1)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p2)
 		(p5)
 		(p9))
 	:effect (and
 		(p2)
 		(p3)
 		(p7)
 		(p8)
 		(not (p1))
 		(not (p5)))
 )

 (:action put-down(0)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p4)
 		(p8))
 	:effect (and
 		(p1)
 		(p5)
 		(p7)
 		(p9)
 		(not (p4)))
 )

 (:action put-down(1)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p7)
 		(p8))
 	:effect (and
 		(p1)
 		(p2)
 		(p5)
 		(p6)
 		(p7)
 		(p9)
 		(not (p3))
 		(not (p8)))
 )

 (:action stack(0_1)
 	:parameters ()
 	:precondition (and
 		(p4)
 		(p5)
 		(p9))
 	:effect (and
 		(p3)
 		(p4)
 		(p6)
 		(p9)
 		(not (p2))
 		(not (p7)))
 )

 (:action stack(1_0)
 	:parameters ()
 	:precondition (and
 		(p3))
 	:effect (and
 		(p1)
 		(p2)
 		(p6)
 		(p8)
 		(not (p3))
 		(not (p4)))
 )

 (:action unstack(0_1)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p4)
 		(p6)
 		(p9))
 	:effect (and
 		(p2)
 		(p3)
 		(p4))
 )

 (:action unstack(1_0)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p2)
 		(p6)
 		(p8))
 	:effect (and
 		(p3)
 		(not (p1))
 		(not (p5)))
 )

)